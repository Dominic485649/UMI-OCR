"""
日志模块

Python:     =========================

from umi_log import logger

logger.debug("调试信息")
logger.info("普通信息")
logger.warning("警告信息")
logger.error("错误信息"))
logger.critical("严重错误信息")

# exc_info 只能在 except 块中开启
logger.error("错误信息", exc_info=True, stack_info=True)
# 覆盖 LogRecord 的属性
logger.debug("信息", extra={"cover": {"filename": "test.txt", "lineno": 999}}

Qml:     =========================

console.log("调试信息")
console.info("普通信息")
console.warn("警告信息")
console.error("错误信息")
console.trace()  // 堆栈信息，级别debug，含函数名、文件名、行号
"""

import os
import sys
import logging
import threading
from logging import LogRecord
if __package__:
    from .hourly_log import HourlyLog
else:
    from hourly_log import HourlyLog

Logs_Dir = os.path.abspath("./logs")
Save_Log_Level = logging.ERROR


class _CoverFilter(logging.Filter):
    def filter(self, record: LogRecord):
        try:
            # 提取自定义信息，覆盖给 record
            cover = record.__dict__.get("cover", {})
            for k, v in cover.items():
                if hasattr(record, k):
                    setattr(record, k, v)
            return True
        except Exception:
            logger.error("日志过滤错误", exc_info=True, stack_info=True)
            return False


# 简化日志级别符号的格式化器
class _LevelFormatter(logging.Formatter):
    # 定义日志级别和对应符号的映射
    LEVEL_SYMBOLS = {
        "DEBUG": " ",
        "INFO": "√",
        "WARNING": "?",
        "ERROR": "×",
        "CRITICAL": "×××",
    }

    def format(self, record):
        # 获取符号，如果没有定义则使用默认级别名称
        levelname = record.levelname
        record.levelsymbol = self.LEVEL_SYMBOLS.get(levelname, levelname)
        return super().format(record)


logger = logging.getLogger("Umi-OCR")
logger.propagate = False
if not hasattr(logger, "hourly"):
    logger.addFilter(_CoverFilter())
    console = logging.StreamHandler(sys.stderr)
    console.addFilter(lambda r: not r.name.startswith("Umi-OCR.native."))
    console.setFormatter(_LevelFormatter("%(asctime)s %(levelsymbol)s %(funcName)s | %(message)s", "%H:%M:%S"))
    logger.addHandler(console)
    logger.hourly = HourlyLog(Logs_Dir)
    logger.addHandler(logger.hourly)
    logger.setLevel(logging.ERROR)


def initialize_logs(settings_path):
    try:
        with open(settings_path, encoding="utf-8-sig") as stream:
            debug = any(line.strip() == "logs.saveLogLevel=DEBUG" for line in stream)
    except (OSError, UnicodeError):
        debug = False
    change_save_log_level("DEBUG" if debug else "ERROR")

    def uncaught(kind, exc, tb):
        logger.critical("未处理异常", exc_info=(kind, exc, tb))

    def thread_error(args):
        if args.exc_type is not SystemExit:
            logger.critical("线程异常退出 %s", args.thread.name if args.thread else "?",
                            exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = uncaught
    threading.excepthook = thread_error


# 获取 QT 日志重定向器
def get_qt_message_handler():
    # 确保在初次调用时才导入QT模块
    from PySide6.QtCore import QtMsgType, QMessageLogContext

    # 处理 QT (QML) 抛出的日志
    def qt_message_handler(mode: QtMsgType, context: QMessageLogContext, msg: str):
        try:
            # 提取信息
            filepath = getattr(context, "file", "?")
            if filepath:
                filename = os.path.basename(filepath)
            else:
                filepath = filename = "?"
            funcName = getattr(context, "function", "?")
            if not funcName:  # 匿名函数
                funcName = r"()=>{}"
            # 覆盖字典
            extra = {
                "cover": {
                    "category": getattr(context, "category", "?"),
                    "filename": filename,
                    "funcName": funcName,
                    "lineno": getattr(context, "line", "?"),
                    "version": getattr(context, "version", "?"),
                    "module": "qml",
                }
            }
            if mode == QtMsgType.QtDebugMsg:
                logger.debug(msg, extra=extra)
            elif mode == QtMsgType.QtInfoMsg:
                logger.info(msg, extra=extra)
            elif mode == QtMsgType.QtWarningMsg:
                logger.warning(msg, extra=extra)
            elif mode == QtMsgType.QtCriticalMsg:
                logger.error(msg, extra=extra)
            elif mode == QtMsgType.QtFatalMsg:
                logger.critical(msg, extra=extra)
        except Exception:
            logger.warning(
                "qt_message_handler error",
                exc_info=True,
                stack_info=True,
            )

    return qt_message_handler


# 更改保存的日志级别，成功返回T
def change_save_log_level(levelname):
    global Save_Log_Level
    # Older installations may still have one of the retired levels.
    if levelname not in ("DEBUG", "ERROR", "NONE", "INFO", "WARNING", "CRITICAL"):
        return False
    debug = levelname == "DEBUG"
    Save_Log_Level = logging.DEBUG if debug else logging.ERROR
    logger.setLevel(Save_Log_Level)
    try:
        logger.hourly.configure(debug)
    except OSError as exc:
        print(f"日志目录不可用 {exc}", file=sys.stderr)
        return False
    logger.debug("日志模式 DEBUG")
    return True


# 打开日志保存目录
def open_logs_dir():
    os.startfile(Logs_Dir)
