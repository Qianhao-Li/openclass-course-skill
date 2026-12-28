# 在板书里读数和比较

在讲解相关量的段落旁单独放 `[[visual:water]]`，把对应示例放到 `visuals.water`。下面是两道自设练习。实际课程按原表、题设或可复算的关系填写数据，标清单位、口径、缺失项和出处。材料只给趋势时保留定性说明，缺少依据的数值留空。正文写出关键读数和推理，学生离线阅读或无法操作时也能跟上。

## 折线图中两池的水位何时相等

题设为甲池起始水位 2 cm，每小时匀速上升 3 cm，乙池起始水位 5 cm，每小时匀速上升 1 cm。先用圆点和菱形认出两条线，悬浮到第 1 小时读出 5 cm 和 6 cm。点图例隐藏甲池，观察乙池每小时的增量，再点一次恢复。第 2 小时甲池高出 1 cm。甲池每小时多升 2 cm，追平起初的 3 cm 需要 1.5 小时。

```json
{
  "engine": "echarts",
  "title": "两池的水位何时相等",
  "description": "题设为匀速上升。悬浮比较同一时刻的水位，点图例单看其中一池，再点一次恢复。",
  "purpose": "用水位差和每小时缩小的差距求追平时刻。",
  "payload": {
    "color": ["#225fa7", "#a7460e"],
    "tooltip": {"trigger": "axis", "confine": true},
    "legend": {"top": 6, "data": ["甲池", "乙池"]},
    "grid": {"containLabel": true, "top": 70, "bottom": 14, "left": 36, "right": 22},
    "xAxis": {"type": "category", "data": ["0 h", "1 h", "2 h"], "boundaryGap": false},
    "yAxis": {"type": "value", "name": "水位 / cm", "min": 0, "max": 10},
    "series": [
      {"name": "甲池", "type": "line", "symbol": "circle", "symbolSize": 9, "showAllSymbol": true, "data": [2, 5, 8]},
      {"name": "乙池", "type": "line", "symbol": "diamond", "symbolSize": 9, "showAllSymbol": true, "lineStyle": {"type": "dashed"}, "data": [5, 6, 7]}
    ]
  },
  "visible_labels": ["甲池", "乙池", "水位 / cm", "1 h"],
  "chart_checks": [
    {"series": "甲池", "index": 1, "expect": ["1 h", "甲池 5"], "legend": "甲池"},
    {"series": "乙池", "index": 2, "expect": ["2 h", "乙池 7"]}
  ]
}
```

等间隔时刻可以用上述类目轴。采样间隔不等时改用数值轴或时间轴与坐标对。只有离散记录时，讲清相邻点连线的含义，推算中间值要说明假设。

## 饼图中隐藏一类后，分母如何变化

题设为一袋 10 枚纸片，圆片 5 枚、方片 3 枚、三角片 2 枚。悬浮方片，读出 3 枚占 30%。点图例隐藏圆片后再看方片，剩余 5 枚中有 3 枚方片，占 60%。点回圆片，分母恢复为 10。纸片数量一直相同，比例取决于当前可见总数。

```json
{
  "engine": "echarts",
  "title": "十枚纸片的形状构成",
  "description": "悬浮读枚数和占比，点图例隐藏圆片，再读方片的占比，最后恢复圆片。",
  "purpose": "用同一组纸片解释分母变化的影响。",
  "payload": {
    "color": ["#225fa7", "#a7460e", "#32625d"],
    "tooltip": {"trigger": "item", "confine": true, "formatter": "{b} {c} 枚 · 可见部分的 {d}%"},
    "legend": {"top": 6, "data": ["圆片", "方片", "三角片"]},
    "series": [{
      "name": "纸片", "type": "pie", "radius": "64%", "center": ["50%", "55%"],
      "label": {"position": "inside", "color": "#fff", "formatter": "{b}\n{c} 枚"},
      "data": [{"name": "圆片", "value": 5}, {"name": "方片", "value": 3}, {"name": "三角片", "value": 2}]
    }]
  },
  "visible_labels": ["圆片", "方片", "三角片", "3 枚"],
  "chart_checks": [
    {"series": "纸片", "index": 1, "expect": ["方片 3 枚", "30%"], "legend": "圆片", "hidden_expect": ["方片 3 枚", "60%"]}
  ]
}
```

饼图适合少量互斥、合计为同一个整体的非负数量。分类可重叠或比例接近时，优先用共用零基线的条形图。两个量的成对观测用散点图，逐点保留坐标和单位。用上述水位题的第 1 小时作例，散点提示格式 `"{a} ({c})"` 可配合 `"expect": ["乙池 (1,6)"]` 核对完整坐标对。

## 复查交互

- [备课](workshop.md)中声明为交互的 ECharts 图位填写 `chart_checks`，其他图表按需填写。它和可选的 `visible_labels` 都放在 `payload` 外。每项用唯一系列名 `series` 和从 0 开始的 `index` 定位数据。把独立复算的读数写进 `expect` 字符串数组。空白和换行会合并。多系列共用默认轴提示时，按横轴标签和当前系列分别核对。
- 填 `legend` 时用系列名，饼图用该扇区的名字。检查器实际悬浮，点击图例核对目标读数消失和图形减少，再恢复并复读。要验证分母变化，像上例那样把 `legend` 设为另一扇区，另写 `hidden_expect` 核对隐藏期间原扇区的新读数。检查报告的 `viewports[].chart_checks` 会记录提示文字、操作位置和三次图例状态。窄屏可用 `OPENCLASS_NARROW=1` 追加。
- 自动操作适用于同类折线、散点、条形或柱形，以及单系列饼图，使用显式 `series.data`、可逐个定位的图形和默认 HTML 提示。混合系列、稠密采样、缩放和其他交互请在离线预览中逐项操作。用原表复算操作前后读数，检查图例、标签、单位和复位。

备课指定交互图时，优先填写自动检查。若图形不在支持范围，须对可操作图表的筛选、缩放等行为实际核对，在 deepening.json 对应的 visuals 条目下添加 manual_check，说明操作与结果。只有实测的动作才可报告。
