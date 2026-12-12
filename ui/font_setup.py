from pathlib import Path

from PyQt5.QtGui import QFont, QFontDatabase, QFontInfo

import utils.config as config

# 当前生效的界面字体族名，供 QSS 等位置引用
_current_family = config.FALLBACK_FONT_FAMILY


def current_font_family():
    # 输入：无
    # 输出：当前界面字体族名（已注册成功则为 Qt 实际匹配到的族名）
    return _current_family


def load_application_font(app):
    # 输入：QApplication 实例 app
    # 输出：实际生效的字体族名；任何异常都会回退到系统字体，不会中断启动
    global _current_family

    family = None
    try:
        font_path = Path(config.FONT_FILE)
        if not font_path.is_file():
            print(f"未找到字体文件 {font_path}，使用回退字体")
        else:
            # 注册字体文件；-1 表示注册失败
            font_id = QFontDatabase.addApplicationFont(str(font_path))
            registered = (
                QFontDatabase.applicationFontFamilies(font_id) if font_id != -1 else []
            )
            if registered:
                # Windows 下注册返回英文族名（Kingnam Maiyuan），而 Qt 字体库与
                # 渲染实际使用的是本地化族名（荆南麦圆体），必须用 QFontInfo 取值，
                # 否则会误判为“系统未安装”并错误回退。
                family = QFontInfo(QFont(registered[0])).family() or registered[0]
            else:
                print("字体文件注册失败，使用回退字体")
    except Exception as exc:  # 字体文件损坏、无权限等异常统一兜底
        print(f"字体加载异常：{exc}，使用回退字体")

    if family is None:
        # 回退字体也不存在时（如非 Windows 环境），直接用应用默认字体
        available = set(QFontDatabase().families())
        family = config.FALLBACK_FONT_FAMILY
        if family not in available:
            family = app.font().family()
        print(f"使用回退字体 {family}")

    _current_family = family
    app.setFont(QFont(family))
    return family
