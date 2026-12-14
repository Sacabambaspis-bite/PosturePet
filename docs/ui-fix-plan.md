# PosturePet UI 层问题排查与完整修复方案

> 文档版本：2026-12-14
> 排查范围：`ui/main_window.py`、`ui/pet_widget.py`、`ui/calibration_dialog.py`、`ui/font_setup.py`、`main.py`（UI 集成部分）
> 技术栈：PyQt5 桌面应用（Windows / macOS / Linux），**不涉及浏览器**，因此原需求中的“主流浏览器兼容性”在本方案中替换为「操作系统 + 显示缩放 + 分辨率 + 多显示器」矩阵。

> 文档状态：14 个问题已全部修复（2026-12-14），其中 UI-01/02/03/06/07/08/09/10/11/12/13/14 本轮实施，UI-04/05 为前置修复。

## 1. 优先级定义

| 级别 | 判定标准 | 处理时限建议 |
| --- | --- | --- |
| P0 | 核心功能不可达、显示错乱、用户数据被错误渲染 | 本迭代必须修复 |
| P1 | 特定环境下明显异常、性能瓶颈、关键交互体验受损 | 本迭代优先修复 |
| P2 | 体验瑕疵、维护性问题、视觉一致性 | 可排期迭代 |

## 2. 问题总览

| ID | 优先级 | 类别 | 问题 | 状态 |
| --- | --- | --- | --- | --- |
| UI-01 | P0 | 响应式 | 主窗口固定 800×600，小屏 / 高缩放下底部内容不可达 | 已修复 |
| UI-02 | P0 | 显示错乱 | 用户输入被 QLabel 当富文本渲染（目标 / 待办 / 任务名） | 已修复 |
| UI-03 | P0 | 交互 | 桌宠气泡越出屏幕，提醒不可见 | 已修复 |
| UI-04 | P0 | 交互 | 校准期间旧基线仍触发告警、音效并暂停番茄钟 | 已修复 |
| UI-05 | P0 | 布局 | 首次启动校准弹窗未居中（父窗口隐藏） | 已修复 |
| UI-06 | P1 | 兼容性 | 未启用 High-DPI，缩放屏幕下模糊、尺寸不一致 | 已修复 |
| UI-07 | P1 | 交互 | 桌宠可被拖出屏幕且无法恢复 | 已修复 |
| UI-08 | P1 | 性能 | 背景图每次 `paintEvent` 全量缩放 | 已修复 |
| UI-09 | P1 | 交互 | 校准弹窗回车即取消、完成瞬间无反馈 | 已修复 |
| UI-10 | P1 | 交互一致性 | 从桌宠打开主窗口时停留在日志页 | 已修复 |
| UI-11 | P2 | 体验 | 休息阶段无跳过 / 暂停入口，按钮禁用无解释 | 已修复 |
| UI-12 | P2 | 样式 | 子对话框继承全局超大字号样式，QMessageBox 视觉突兀 | 已修复 |
| UI-13 | P2 | 可访问性 | 按钮 / 滑块无焦点可视样式，键盘导航不可见 | 已修复 |
| UI-14 | P2 | 维护性 | 背景图拉伸失真与 UI 路径大量 `print` 调试输出 | 已修复 |

---

## 3. P0 问题详情

### UI-01 主窗口固定尺寸导致内容不可达

**修复前**：窗口被 `setFixedSize(800, 600)` 锁死，无法缩放/最大化；在 1366×768 @150% 缩放（逻辑可用区约 910×512）或分屏窄窗口下，底部「查看日志」按钮、待办列表被裁掉且无法滚动到。

**修复后**：设置最小尺寸 + 可缩放，日志页与设置区在窄窗口下自动换行/滚动，所有操作始终可达。

**根因**
- [main_window.py#L368](file:///D:/mydemos/PosturePet/ui/main_window.py#L368) 使用 `setFixedSize`，同时左右两栏为固定 6:4 比例、无最小宽度约束与整体滚动容器。

**影响范围**
- 小尺寸笔记本、系统缩放 150%+、外接投影、分屏场景；主界面与日志页均受影响。

**修复步骤**
1. `setFixedSize` 改为 `setMinimumSize(760, 560)` + `resize(800, 600)`。
2. 主页面外层增加 `QScrollArea`（或在高度不足时启用），保证纵向内容可滚动。
3. 左右栏设置合理的最小宽度（如左 420、右 260），窗口过窄时改为上下堆叠或保持最小宽度限制。

**代码示例**

```python
# ui/main_window.py
- self.setFixedSize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
+ self.setMinimumSize(760, 560)
+ self.resize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)

# 主页面外层加滚动容器
+ scroll = QScrollArea()
+ scroll.setWidgetResizable(True)
+ scroll.setFrameShape(QFrame.NoFrame)
+ scroll.setWidget(page)
+ return scroll

# 右侧卡片避免被挤压
+ right_card.setMinimumWidth(260)
+ left_card.setMinimumWidth(420)
```

**验证标准**
- 在 1366×768 缩放 100% / 125% / 150% 下，`查看日志`、`重新校准`、待办最后一条均可点击。
- 窗口缩小到最小尺寸时出现纵向滚动条，内容不重叠、不截断。

**已实施（2026-12-14）**
- `setFixedSize` → `setMinimumSize(760, 560) + resize(800, 600)`。
- 主页面外层包 `QScrollArea`（`widgetResizable=True`、隐藏水平滚动条），左右卡片设置最小宽度 420 / 260。
- 验证：最小尺寸 760×560 生效，主页面为可缩放滚动容器，900×640 可正常调整。

**回归要点**
- 桌宠缩放、日志页切换、待办增删改布局。
- 背景图随窗口缩放后的清晰度与遮罩效果。

**上线注意**
- 去掉固定尺寸后需确认背景图在非 4:3 比例下的显示方式（已通过等比铺满 + 居中裁切处理，见 UI-14）。
- 若有截图类验收标准，需要同步更新。

---

### UI-02 用户输入被当作富文本渲染

**修复前**：用户把目标写成 `A<B`、待办写成 `<b>加班</b>` 时，界面文字被截断或加粗/变色，显示与真实内容不一致。

**修复后**：所有用户可控文本按纯文本渲染，原样显示。

**根因**
- `QLabel.setText()` 会自动探测富文本（Qt 默认 `Qt.AutoText`）。涉及位置：
  - 目标标签 [main_window.py#L406](file:///D:/mydemos/PosturePet/ui/main_window.py#L406)、[#L725](file:///D:/mydemos/PosturePet/ui/main_window.py#L725)、[#L762](file:///D:/mydemos/PosturePet/ui/main_window.py#L762)
  - 待办文本 [main_window.py#L819](file:///D:/mydemos/PosturePet/ui/main_window.py#L819)、编辑后回填 [#L893](file:///D:/mydemos/PosturePet/ui/main_window.py#L893)
  - 时长弹窗任务名 [main_window.py#L329](file:///D:/mydemos/PosturePet/ui/main_window.py#L329)
  - 删除确认框中的待办名 [#L902](file:///D:/mydemos/PosturePet/ui/main_window.py#L902)
- 日志正文使用 `setPlainText`（[#L669](file:///D:/mydemos/PosturePet/ui/main_window.py#L669)、[#L672](file:///D:/mydemos/PosturePet/ui/main_window.py#L672)），本身是安全的，无需改动。

**影响范围**
- 目标、待办、任务时长弹窗、删除确认框；不会造成脚本执行，但会造成显示错乱与信息丢失。

**修复步骤**
1. 对所有承载用户输入的 `QLabel` 调用 `setTextFormat(Qt.PlainText)`。
2. 删除确认框对文本做转义或使用 `Qt.PlainText` 形式的 `QMessageBox`（默认已按富文本处理，推荐统一转义）。
3. 在 `_append_todo_row`、`_edit_todo`、`_edit_target`、`apply_target` 中统一处理，避免遗漏。

**代码示例**

```python
from html import escape

# 目标 / 待办等用户文本标签：显式声明纯文本
self.target_label.setTextFormat(Qt.PlainText)
self.target_label.setText(f"目标：{target}")

text_label.setTextFormat(Qt.PlainText)
text_label.setText(todo["text"])

# 删除确认：转义后再拼接
QMessageBox.question(
    self,
    "删除待办",
    f"确定删除待办「{escape(todo['text'])}」吗？",
    QMessageBox.Yes | QMessageBox.No,
    QMessageBox.No,
)
```

**验证标准**
- 目标输入 `A<B & C`、待办输入 `<b>bold</b>`、`<img src=x>`，界面逐字原样显示，不出现加粗、缺字或空白。
- 日志页中相同文本也保持原样（已有 `setPlainText`，回归确认）。

**已实施（2026-12-14）**
- `target_label`、待办 `text_label`、任务时长弹窗的任务名均设置 `Qt.PlainText`。
- 删除确认框改为显式 `QMessageBox` 并设置 `setTextFormat(Qt.PlainText)`，避免转义实体被原样显示。
- 验证：`A<B & <b>bold</b>`、`<b>加班</b> & <img src=x>` 均逐字显示，`textFormat() == Qt.PlainText`。

**回归要点**
- 待办新建 / 编辑 / 删除确认框 / 待办启动后的目标同步。
- 超长文本换行（配合 UI-01 的滚动区域）。

**上线注意**
- 历史数据库中的文本无需迁移，仅渲染层修改。

---

### UI-03 气泡越出屏幕

**修复前**：桌宠靠近屏幕顶部或右边缘时，气泡向上/向右溢出，文字被裁掉；拖到副屏边缘更明显。

**修复后**：气泡始终被约束在当前屏幕可用区域内，空间不足时自动翻转或平移。

**根因**
- [pet_widget.py#L238-L246](file:///D:/mydemos/PosturePet/ui/pet_widget.py#L238-L246) 只做居中计算，未与 `QApplication.screenAt()` / `availableGeometry()` 求交。
- 气泡高度随文本增长（[#L265-L289](file:///D:/mydemos/PosturePet/ui/pet_widget.py#L265-L289)），桌宠靠近顶部时 `y` 可能为负。

**影响范围**
- 所有气泡：警告、情绪关怀、离开/回归、计时剩余时间、励志语。

**修复步骤**
1. 计算气泡目标矩形。
2. 用桌宠中心所在屏幕的 `availableGeometry()` 做 clamp。
3. 顶部空间不足时把气泡翻转到桌宠下方（与顶部对称）。
4. 缩放/移动窗口时复用同一方法，避免两处逻辑分叉。

**代码示例**

```python
# ui/pet_widget.py
def _move_bubble(self):
    top_center = self.mapToGlobal(QPoint(self.width() // 2, 0))
    x = top_center.x() - self.bubble.width() // 2
    y = top_center.y() - self.bubble.height() - BUBBLE_GAP + BUBBLE_SHADOW_MARGIN

    screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
    if screen is not None:
        area = screen.availableGeometry()
        # 顶部放不下则翻转到桌宠下方
        if y < area.top():
            y = self.mapToGlobal(QPoint(0, self.height())).y() + BUBBLE_GAP - BUBBLE_SHADOW_MARGIN
        # 左右、底部兜底 clamp
        x = max(area.left(), min(x, area.right() - self.bubble.width()))
        y = max(area.top(), min(y, area.bottom() - self.bubble.height()))
    self.bubble.move(x, y)
```

**验证标准**
- 桌宠位于每个屏幕四角、任务栏边缘时，气泡完整可见且不遮挡桌宠图标本体。
- 气泡文本为 3 行以上时仍完整显示。
- 多显示器不同 DPI 下位置正确。

**已实施（2026-12-14）**
- `_move_bubble` 按桌宠中心所在屏幕取 `availableGeometry()`，顶部空间不足时翻转到桌宠下方，并对左右 / 底部做 clamp。
- 新增 `test_bubble_stays_on_screen` 用例：屏幕四角均断言气泡矩形落在可用区域内。
- 验证：四个角 `inside=True`，桌宠交互用例 10/10 通过。

**回归要点**
- 计时空闲/激活、情绪气泡、离开暂停提示、皮肤切换（双击）。
- 拖动桌宠时气泡跟随。

---

### UI-04 校准期间旧基线仍触发告警（已修复）

**修复前**：校准弹窗打开后，摄像头线程继续用旧基线判定，用户因穿衣/耳机/角度变化大概率触发 `WARNING`，在弹窗背后播放警告音、弹气泡、暂停番茄钟并累加警告数。

**修复后**：校准期间冻结状态机、情绪、距离、离开判定，只上报原始指标；校准结束后从零评估。

**根因**
- [main.py](file:///D:/mydemos/PosturePet/main.py#L90-L110) 只负责弹窗与指标转发，未通知检测线程进入校准态。
- [camera_thread.py#L207-L225](file:///D:/mydemos/PosturePet/core/camera_thread.py#L207-L225) 每帧继续 `state_machine.update()` 并发射 `status_changed`。

**修复内容**
- 新增 `CameraThread.set_calibrating(bool)`；校准期间冻结判定与 `status_changed`/`emotion_changed`/`user_away`，保留 `metrics_ready`。
- 校准开始时若桌宠处于警告态，静默切回 `NORMAL` 并同步 `_last_state`，避免结束后停留在旧动图。

**验证标准**
- 使用旧基线但姿态正常站立，打开校准后 3 秒内无警告气泡、无音效、番茄钟不被暂停、`warning_count` 不增加。
- 取消校准后状态机恢复正常判定。

**回归要点**
- 冷却锁、离开暂停、情绪关怀不受影响（已跑 33 个用例）。
- 关闭坐姿识别时打开校准，自动开启识别。

**上线注意**
- 行为变化需在发布说明中注明：校准期间不再产生任何提醒。

---

### UI-05 首次启动校准弹窗未居中（已修复）

**修复前**：启动时仅显示桌宠，主窗口隐藏；弹窗以隐藏父窗口的几何中心定位，出现在屏幕左上或部分出屏。

**修复后**：父窗口可见时相对父窗口居中，否则按屏幕可用区域居中；居中前 `adjustSize()`。

**根因**
- [calibration_dialog.py](file:///D:/mydemos/PosturePet/ui/calibration_dialog.py#L252-L269) 无条件使用 `parent.frameGeometry().center()`；[main.py](file:///D:/mydemos/PosturePet/main.py#L63) 启动时未显示主窗口。

**验证标准**
- 首次启动（删除 `user_baseline` 或换新数据库）弹窗位于屏幕正中（误差 ≤ 2px，已实测 `(400,300)` vs 屏幕中心 `(399,299)`）。
- 从设置区重新校准时相对主窗口居中。

**回归要点**
- 多显示器、窗口已显示 / 已隐藏两种路径。

---

## 4. P1 问题详情

### UI-06 未启用 High-DPI

**修复前**：Windows 125%/150% 缩放下界面发虚，字体边缘模糊，位图被系统拉伸。

**修复后**：启用 Qt 高 DPI 缩放与高分辨率位图，文字清晰、尺寸与系统缩放一致。

**根因**
- [main.py#L46](file:///D:/mydemos/PosturePet/main.py#L46) 直接创建 `QApplication`，项目内无 `Qt.AA_EnableHighDpiScaling` / `AA_UseHighDpiPixmaps`。

**修复步骤**
1. 在创建 `QApplication` **之前**设置属性。
2. Qt 5.14+ 可设置 `HighDpiScaleFactorRoundingPolicy`，避免 125% 被取整为 100%/200%。

**代码示例**

```python
# main.py，必须在 QApplication(...) 之前
from PyQt5.QtCore import Qt
QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
try:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
except AttributeError:
    pass  # Qt < 5.14 忽略
app = QApplication(sys.argv)
```

**验证标准**
- 125% / 150% / 200% 缩放下截图对比：无模糊、无 1px 错位。
- 主窗口逻辑尺寸保持 800×600，不出现控件被截断。
- 桌宠 GIF 视觉尺寸符合 `PET_SCALE` 预期。

**已实施（2026-12-14）**
- 新增 `enable_high_dpi()`，在 `QApplication` 创建前启用 `AA_EnableHighDpiScaling`、`AA_UseHighDpiPixmaps`，并设置 `PassThrough` 舍入策略（Qt < 5.14 自动跳过）。
- 验证（Qt 5.15.2）：两个属性 `testAttribute` 均为 `True`，33 个用例全部通过。

**回归要点**
- 气泡定位与 clamp（UI-03）在缩放后重新验证。
- 背景图清晰度。

**上线注意**
- 该属性必须在 `QApplication` 构造前设置，放在 `main()` 首行；对 macOS Retina 需额外验证。

---

### UI-07 桌宠可被拖出屏幕且无法恢复

**修复前**：左键拖拽没有边界限制，可将桌宠拖到屏幕外，之后只能重启或改配置恢复。

**修复后**：拖拽范围限制在所属屏幕可用区域内，至少保留可见区域。

**根因**
- [pet_widget.py#L588-L597](file:///D:/mydemos/PosturePet/ui/pet_widget.py#L588-L597) 直接 `self.move(...)`，未取屏幕可用区域。

**代码示例**

```python
def mouseMoveEvent(self, event):
    if self.drag_offset is not None and event.buttons() & Qt.LeftButton:
        ...
        target = event.globalPos() - self.drag_offset
        screen = QApplication.screenAt(event.globalPos()) or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            # 至少保留 40px 可见，避免完全拖出
            min_x = area.left() - self.width() + 40
            max_x = area.right() - 40
            min_y = area.top()
            max_y = area.bottom() - 40
            target.setX(max(min_x, min(target.x(), max_x)))
            target.setY(max(min_y, min(target.y(), max_y)))
        self.move(target)
```

**验证标准**
- 向四个方向拖出屏幕时桌宠始终至少保留 40px 可见。
- 多显示器之间拖动可正常跨越（屏幕判定按鼠标所在屏幕）。

**已实施（2026-12-14）**
- `mouseMoveEvent` 增加 `_clamp_to_screen()`：按鼠标所在屏幕的 `availableGeometry()` 限制位置，四向均保留 `PET_VISIBLE_MARGIN = 40` 像素。
- 新增 `test_drag_keeps_pet_visible_on_screen`，向右下 / 左上拖出 3000px 后断言可见区域不小于 40×40。
- 验证：桌宠交互用例 11/11 通过，单击 / 双击判定不受影响。

**回归要点**
- 单击 / 双击判定不受 clamp 影响（拖动阈值逻辑保持不变）。
- 气泡跟随（moveEvent 触发重定位）。

---

### UI-08 背景图每次重绘全量缩放

**修复前**：`paintEvent` 内对原图做 `scaled(size, SmoothTransformation)`，窗口重绘（切换页、拖拽缩放）时产生明显 CPU 占用。

**修复后**：仅在尺寸变化时缓存缩放结果，绘制时直接 `drawPixmap`。

**根因**
- [main_window.py#L207-L217](file:///D:/mydemos/PosturePet/ui/main_window.py#L207-L217) 在绘制热路径做高质量缩放。

**代码示例**

```python
def __init__(self, image_path, parent=None):
    ...
    self._source = QPixmap(image_path)
    self._scaled = QPixmap()

def resizeEvent(self, event):
    super().resizeEvent(event)
    if not self._source.isNull() and self.size() != self._scaled.size():
        self._scaled = self._source.scaled(
            self.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )

def paintEvent(self, event):
    painter = QPainter(self)
    if not self._scaled.isNull():
        painter.drawPixmap(0, 0, self._scaled)
    painter.fillRect(self.rect(), QColor(255, 255, 255, 120))
```

**验证标准**
- 连续切换主页面/日志页 20 次，背景绘制耗时显著下降（可用 `QElapsedTimer` 记录）。
- 缩放窗口后背景立即更新、无残影。

**已实施（2026-12-14）**
- `BackgroundWidget` 增加 `_scaled` 缓存：仅在控件尺寸或设备像素比变化时重新缩放，`resizeEvent` 与 `paintEvent` 共用 `_update_scaled()`。
- 按 `devicePixelRatioF()` 生成物理像素图并标记 DPR，配合 High-DPI 保持清晰。
- 验证：连续两次 `grab()` 重绘后缓存对象未被替换；`resize(700,500)` 后缓存更新为 700×500。

**上线注意**
- 窗口尺寸未变化时不得重复缩放；需在 `resizeEvent` 中判空。

---

### UI-09 校准弹窗回车即取消、完成无反馈

**修复前**：唯一按钮「取消」成为默认按钮，按回车直接退出校准；完成瞬间窗口立即关闭，用户看不到「完成 / 100%」。

**修复后**：回车不再误取消；完成后停留约 0.5 秒展示成功状态再关闭。

**根因**
- [calibration_dialog.py#L120-L123](file:///D:/mydemos/PosturePet/ui/calibration_dialog.py#L120-L123) 未设置 `setAutoDefault(False)`。
- [calibration_dialog.py#L229-L243](file:///D:/mydemos/PosturePet/ui/calibration_dialog.py#L229-L243) 设置完成态后立即 `accept()`。

**代码示例**

```python
self.cancel_button.setAutoDefault(False)
self.cancel_button.setDefault(False)

# _finish 末尾
self.progress_bar.setValue(100)
self.countdown_label.setText("完成")
QTimer.singleShot(500, self.accept)
```

**验证标准**
- 校准过程中按回车窗口不关闭、倒计时继续。
- 完成后「完成」与 100% 至少可见 400ms。

**已实施（2026-12-14）**
- 「取消」按钮 `setAutoDefault(False)` + `setDefault(False)`，并重写 `keyPressEvent` 忽略 Enter/Return（Esc 仍可退出）。
- `_finish()` 先展示「完成 / 100%」，`QTimer.singleShot(500, self.accept)` 后再关闭。
- 新增 2 个用例：回车不取消、完成后停留展示再自动关闭；校准用例 16/16 通过。

**回归要点**
- 取消按钮、Esc、窗口关闭均能正确停止计时并恢复摄像头告警（`set_calibrating(False)`）。

---

### UI-10 从桌宠打开主窗口停留在日志页

**修复前**：用户上次停留在日志页，之后单击桌宠/右键打开主窗口仍显示日志页，找不到计时主界面。

**修复后**：从桌宠入口打开时统一回到主页面；主窗口内「返回」逻辑不变。

**根因**
- [main.py#L294](file:///D:/mydemos/PosturePet/main.py#L294) 与托盘「显示主界面」直接 `main_window.show`，`QStackedWidget` 保留上次索引。

**代码示例**

```python
# main.py
pet.open_main_window.connect(lambda: (main_window.show_main_page(), main_window.show()))
```

**验证标准**
- 在日志页隐藏窗口后，单击/右键桌宠均显示番茄钟主页。
- 托盘「显示主界面」行为一致。

**已实施（2026-12-14）**
- 新增 `show_main_window()`：先 `show_main_page()` 再 `show()`；桌宠 `open_main_window` 与托盘「显示主界面」统一复用。
- 新增用例 `test_open_main_window_resets_to_main_page`；校准套件 17/17 通过。

**回归要点**

---

## 5. P2 问题详情

### UI-11 休息阶段缺少跳过/暂停入口

**修复前**：`BREAKING` 时开始按钮被禁用且文案为「休息中」，提前结束也禁用，用户无法跳过休息。

**修复后**：休息阶段提供「跳过休息」按钮（复用 `end_button`），并保留状态说明。

**根因**
- [main_window.py#L741-L745](file:///D:/mydemos/PosturePet/ui/main_window.py#L741-L745) 禁用全部操作按钮，产品上无跳过路径。

**修复建议**
- `BREAKING` 时 `end_button.setEnabled(True)` 且文案改为「跳过休息」，点击后走既有提前结束/切换逻辑（需与 `core/pomodoro.py` 的 `skip_break` 能力对齐；若无此方法则新增，不改 UI 之外行为）。

**已实施（2026-12-14）**
- `Pomodoro` 新增 `skip_break()`：仅 `BREAKING` 生效，停止计时、恢复专注时长、回到 `IDLE` 并发 `tick`；其余状态返回 `False`。
- `MainWindow` 新增 `break_skip_requested` 信号；`BREAKING` 时 `end_button` 变「跳过休息」可点击，`_confirm_early_end` 在该状态直接发信号（不弹提前结束确认）；回到 `IDLE` 自动还原「提前结束」并禁用。
- `main.py` 连接 `on_skip_break`，专注在进入休息时已结算，跳过不会重复结算。
- 新增 `test_pomodoro.py`（3 例）与 `test_breaking_state_exposes_skip_break`；校准套件 18/18、番茄钟 3/3 通过。

**验证标准**
- 休息中可一键跳过并进入下一阶段；按钮状态与番茄钟状态一致。

**回归要点**
- 离开暂停、警告暂停、倒计时显示。

---

### UI-12 子对话框继承全局超大字号样式

**修复前**：`QMessageBox`、`TargetDialog`、`TodoDialog` 继承主窗口 `QWidget { font-size: 25px }` 与绿色按钮样式，确认框按钮与正文过大、主次按钮同色。

**修复后**：对话框使用统一但收敛的字号（如 18px），主按钮绿色、次按钮 ghost 样式。

**根因**
- [main_window.py#L369](file:///D:/mydemos/PosturePet/ui/main_window.py#L369) 对整个窗口设置全局样式，样式表会向下传递给子对话框。

**修复建议**
- 在 `STYLE_SHEET` 增加 `QDialog QWidget { font-size: 18px; }`、`QDialogButtonBox QPushButton { min-height: 36px; }`，或为对话框单独设置 `setStyleSheet`。
- 为主/次按钮设置 `objectName` 并复用 `ghostButton` 样式。

**验证标准**
- 编辑目标、待办、删除确认弹窗在 800×600 与最小窗口下均不裁切、按钮层级清晰。

**已实施（2026-12-14）**
- `STYLE_SHEET` 增加 `QDialog` / `QDialog QLabel` / `QLineEdit` / `QSpinBox` / `QCheckBox` / `QDialogButtonBox QPushButton` 规则，对话框统一收敛到 18px。
- 新增 `_style_dialog_button_box()`：取消按钮标记为 `ghostButton` 次要样式，确定按钮保持主色。
- 验证：`TargetDialog` 字号 18px、取消按钮 `ghostButton`、主界面计时字号仍为 90px；校准套件 19/19 通过。

---

### UI-13 缺少焦点可视样式

**修复前**：键盘 Tab 切换时看不出当前焦点，按钮按下无反馈（删除/编辑按钮无 `:pressed`）。

**修复后**：为按钮、滑块、复选框增加 `:focus` 边框样式，删除/编辑按钮补 `:pressed`。

**代码示例**

```css
QPushButton:focus { border: 2px solid #1F2D3D; }
QSlider::handle:horizontal:focus { border-color: #1F2D3D; }
QPushButton#todoDelete:pressed { background-color: rgba(255, 220, 220, 245); }
```

**验证标准**
- 仅用键盘可完成：开始/暂停、切换日志维度、增删待办、取消对话框。
- 焦点态在浅色背景下对比度足够。

**已实施（2026-12-14）**
- 通用按钮预留 2px 透明边框，`:focus` 只换颜色不改变尺寸；ghost / 时段 / 待办按钮补充同名焦点规则。
- 滑块焦点改变 groove 与 handle 颜色；复选框焦点加粗变色；对话框输入框焦点显示绿色描边。
- 待办编辑 / 删除按钮补充 `:pressed` 反馈。
- 用例 `test_keyboard_focus_is_visible` 验证可聚焦与规则存在；像素级对比建议真机复核。
- 校准套件 20/20 通过。

---

### UI-14 背景图拉伸失真与调试输出

**修复前**：背景图使用 `IgnoreAspectRatio`，窗口比例变化时人像/场景被拉伸。

**修复后**：使用 `KeepAspectRatioByExpanding` + 居中裁切，保持比例。

**根因**
- [main_window.py#L266-L316](file:///D:/mydemos/PosturePet/ui/main_window.py#L266-L316)。

**代码示例**

```python
scaled = self._source.scaled(
    self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
)
x = (scaled.width() - self.width()) // 2
y = (scaled.height() - self.height()) // 2
painter.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
```

**同时建议**：清理 UI 热路径 `print`（`pet_widget.show_bubble`、状态切换日志），改为 `logging` 且按 `DEBUG` 级别输出，避免控制台 I/O 影响帧率与用户体验。

**验证标准**
- 任意窗口比例下背景无拉伸，主体内容居中。
- 正常运行时控制台无高频输出。

**已实施（2026-12-14）**
- 背景缩放改为 `KeepAspectRatioByExpanding`，绘制时按逻辑尺寸居中负偏移，超出窗口部分自动裁切；新增 `_scaled_target` 记录缓存目标，避免 expands 后尺寸不等导致每帧重建。
- 验证：800×600 背景在 900×600 窗口下缩放为 900×675（比例一致、完整覆盖），连续重绘缓存复用。
- `pet_widget` 气泡显示与情绪静默日志改为 `logging.debug`，控制台不再逐条刷屏；资源缺失等异常日志保留。
- 回归：校准 20/20、桌宠 11/11、番茄钟 3/3、离开回归 10/10 全部通过。

---

## 6. 回归测试要点

### 6.1 自动化（已有 + 建议补充）

已有用例：`test_user_presence.py`（10）、`test_pet_clicks.py`（11，含气泡边界与拖拽边界收敛）、`test_calibration.py`（20）、`test_pomodoro.py`（3）。

建议补充（均可 offscreen 运行）：

| 用例 | 验证内容 |
| --- | --- |
| `test_label_plain_text` | 目标/待办含 `<b>`、`&`、`<img>` 时按纯文本渲染 |
| `test_window_resizable` | 窗口可缩到最小尺寸，日志按钮仍可见（`isVisible` + geometry 断言） |

> 气泡边界（`test_bubble_stays_on_screen`）与拖拽边界（`test_drag_keeps_pet_visible_on_screen`）已随 UI-03、UI-07 补充到 `test_pet_clicks.py`；回车不取消（`test_dialog_enter_does_not_cancel`）、完成反馈（`test_dialog_shows_completion_before_close`）与主页复位（`test_open_main_window_resets_to_main_page`）已随 UI-09、UI-10 补充到 `test_calibration.py`。

### 6.2 手动矩阵（桌面应用）

| 维度 | 覆盖项 |
| --- | --- |
| 操作系统 | Windows 10 / 11；macOS（Retina）；Ubuntu（X11 与 Wayland） |
| 显示缩放 | 100% / 125% / 150% / 200% |
| 分辨率 | 1366×768、1600×900、1920×1080、2560×1440 |
| 多显示器 | 双屏同 DPI、双屏不同 DPI、副屏在左（负坐标） |
| 交互路径 | 单击 / 双击 / 拖拽 / 右键；首启校准 / 重校 / 取消校准；开始 / 暂停 / 继续 / 提前结束；离开暂停 / 回归；日志三维度切换；待办增删改与启动；托盘显示与退出 |
| 边界文本 | 40 字目标、含 `<` `&` 的待办、无时长待办、超长警告气泡 |

## 7. 上线注意事项

1. **分批提交**：建议按 P0（UI-01~05）→ P1（06~10）→ P2（11~14）拆成 3 个 PR，避免一次改动过大难以回滚。
2. **High-DPI 属性位置**：必须在 `QApplication` 构造前设置，否则不生效。
3. **固定尺寸改动影响面**：主窗口由固定改为可缩放会影响背景图、日志列表与两栏比例，需重新走查全部页面。
4. **纯文本渲染**：无需数据库迁移，历史数据直接生效；需确认导出/统计逻辑不受影响。
5. **校准行为变化**：校准期间不再产生告警/音效/暂停，属于行为变更，写入发布说明。
6. **气泡 clamp 与拖拽 clamp**：涉及多屏坐标，需在 Windows 负坐标副屏环境实测。
7. **不改动**：`core/` 检测算法、数据库表结构、番茄钟时长与结算逻辑保持不变；UI-11 仅新增 `skip_break()`，不影响原计时流程。
8. **回滚方案**：按 PR 粒度 `git revert`；无数据迁移与配置变更，回滚无额外成本。
