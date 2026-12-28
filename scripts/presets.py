"""Optional compact component specifications. Only standard Studio data is exported."""

from math import isfinite

from course import need, nonempty


def number(v):
    return type(v) in (int, float) and isfinite(v)


def chart_number(v):
    return f"{int(v) if v == int(v) else v:,}"


def expand(v):
    need(isinstance(v, dict), "图位需为对象")
    if "preset" not in v:
        return v
    opts = dict(v)
    kind = opts.pop("preset")
    out = {key: opts.pop(key, None) for key in ("title", "description", "purpose")}
    need(all(map(nonempty, out.values())), "组件须有 title、description 和 purpose")
    if kind == "slider":
        label, low, high, step, start = opts.pop("input")
        need(
            nonempty(label)
            and all(map(number, (low, high, step, start)))
            and low <= start <= high
            and low < high
            and step > 0,
            "核对输入范围和步长",
        )
        for x in (start, high):
            n = (x - low) / step
            need(abs(round(n) - n) < 1e-7, "初值与端点必须位于可到达的档位")
        outputs = []
        for row in opts.pop("outputs"):
            need(
                isinstance(row, list) and 2 <= len(row) <= 4 and all(map(nonempty, row[:2])),
                "每行依次填名称、表达式、可选小数位和单位",
            )
            digits = row[2] if len(row) >= 3 else 2
            unit = row[3] if len(row) == 4 else ""
            need(
                type(digits) is int and 0 <= digits <= 8 and isinstance(unit, str), "核对精度及单位"
            )
            outputs.append(dict(label=row[0], expression=row[1], digits=digits, unit=unit))
        need(outputs, "补齐输出")
        out.update(
            engine="parameter",
            payload={
                "input": dict(label=label, min=low, max=high, step=step, initial=start),
                "outputs": outputs,
            },
        )
        if "checkpoints" in opts:
            checks = opts.pop("checkpoints")
            need(isinstance(checks, list) and len(checks) > 0, "请提供可复算的抽查点")
            for x, results in checks:
                need(
                    number(x)
                    and low <= x <= high
                    and abs((x - low) / step - round((x - low) / step)) < 1e-7,
                    "抽查点必须在滑杆档位上",
                )
                need(
                    isinstance(results, list)
                    and len(results) == len(outputs)
                    and all(number(y) or y is None for y in results),
                    "每项输出需有预期数值，无定义填 null",
                )
            out["checkpoints"] = checks
    elif kind == "quiz":
        qs = []
        for i, q in enumerate(opts.pop("questions")):
            prompt, choices, answer, explanation, feedback = q
            need(
                nonempty(prompt)
                and nonempty(explanation)
                and isinstance(choices, list)
                and len(choices) >= 2
                and all(map(nonempty, choices))
                and len(set(choices)) == len(choices)
                and type(answer) is int
                and 0 <= answer < len(choices)
                and isinstance(feedback, list)
                and len(feedback) == len(choices)
                and all(nonempty(f) or (j == answer and f == "") for j, f in enumerate(feedback)),
                f"第 {i + 1} 题需互异选项、有效答案以及逐项错因反馈",
            )
            qs.append(
                dict(
                    id=f"q{i + 1}",
                    prompt=prompt,
                    choices=choices,
                    answer=answer,
                    explanation=explanation,
                    choice_feedback=feedback,
                )
            )
        need(qs, "没有测验题")
        out.update(
            engine="activity",
            payload=dict(kind="quiz", locale=opts.pop("locale", "zh"), questions=qs),
        )
    elif kind == "compare":
        labels, unit, series = (opts.pop(key) for key in ("labels", "unit", "series"))
        need(
            isinstance(labels, list)
            and len(labels) >= 2
            and all(map(nonempty, labels))
            and len(set(labels)) == len(labels)
            and nonempty(unit),
            "请核对横轴及纵轴单位",
        )
        need(
            isinstance(series, dict) and 2 <= len(series) <= 4 and all(map(nonempty, series)),
            "比较图需二至四个同口径系列",
        )
        lines, checks = [], []
        for i, (name, values) in enumerate(series.items()):
            if number(values):
                values = [values] * len(labels)
            need(
                isinstance(values, list)
                and len(values) == len(labels)
                and all(map(number, values)),
                "比较图各组读数须与横轴逐项对应",
            )
            lines.append(
                {
                    "name": name,
                    "type": "line",
                    "data": values,
                    "symbolSize": 8,
                    "symbol": ("circle", "diamond", "triangle", "rect")[i],
                    "showAllSymbol": True,
                    "lineStyle": {"type": ("solid", "dashed", "dotted", "solid")[i]},
                }
            )
            idx = round(i * (len(labels) - 1) / (len(series) - 1))
            checks.append(
                {
                    "series": name,
                    "index": idx,
                    "legend": name,
                    "expect": [labels[idx], name + " " + chart_number(values[idx])],
                }
            )
        out.update(
            engine="echarts",
            payload={
                "animation": False,
                "color": ["#21638b", "#ac4c1b", "#217554", "#764499"],
                "tooltip": {"trigger": "axis", "confine": True},
                "legend": {"top": 4, "data": list(series)},
                "grid": {"containLabel": True, "top": 88, "bottom": 22, "left": 28, "right": 24},
                "xAxis": {"type": "category", "data": labels, "boundaryGap": False},
                "yAxis": {"type": "value", "name": unit},
                "series": lines,
            },
            chart_checks=checks,
        )
    elif kind in ("line", "bar", "pie"):
        categories, name, values = (opts.pop(k) for k in ("labels", "name", "values"))
        need(
            isinstance(categories, list)
            and isinstance(values, list)
            and len(categories) == len(values)
            and len(values) >= 2
            and nonempty(name)
            and all(map(nonempty, categories))
            and len(set(categories)) == len(categories)
            and all(map(number, values)),
            "图表需要同长的一组互异类别与有限读数",
        )
        pie = kind == "pie"
        chart = dict(tooltip=dict(trigger="item" if pie else "axis", confine=True), animation=False)
        if pie:
            need(all(v > 0 for v in values), "饼图仅用于正值且互斥的组成项")
            data = [dict(name=k, value=v) for k, v in zip(categories, values)]
            chart.update(
                legend={"bottom": 3, "type": "scroll"},
                series=[
                    dict(
                        name=name,
                        type=kind,
                        radius="58%",
                        center=["50%", "44%"],
                        label={"show": False},
                        data=data,
                    )
                ],
            )
        else:
            chart.update(
                grid={"containLabel": True, "left": 20, "right": 20, "top": 40, "bottom": 24},
                xAxis={"type": "category", "data": categories},
                yAxis={"type": "value", "name": name},
                series=[dict(type=kind, name=name, data=values)],
            )
        checks = []
        for idx in opts.pop("indices", [0, len(values) - 1]):
            need(type(idx) is int and 0 <= idx < len(values), "核对图表检验点序号")
            v = chart_number(values[idx])
            checks.append(dict(series=name, index=idx, expect=[categories[idx], v]))
        need(checks, "至少需要一个检验点")
        out.update(engine="echarts", payload=chart, chart_checks=checks)
    elif kind in ("mindmap", "flow"):
        body = opts.pop("source")
        need(nonempty(body), "缺少结构图文本")
        out.update(engine="markmap" if kind == "mindmap" else "mermaid", payload=body)
    elif kind == "graph":
        data = {k: opts.pop(k) for k in ("bounds", "geometry", "expressions") if k in opts}
        need(data.get("expressions") or data.get("geometry"), "补充曲线或几何对象")
        out.update(engine="functions", payload=data)
    else:
        raise ValueError("未知预设，请使用原生组件或补齐规范 " + str(kind))
    need(not opts, "检查未使用的组件字段 " + str(sorted(opts)))
    return out
