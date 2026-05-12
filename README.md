# logging-demo

这个目录把 vLLM 日志设计里最值得复用的部分，提炼成了一个小而通用的
Python 模块。

目标不是逐字照搬 vLLM，而是保留那些高价值、低耦合的设计：

- 基于 `logging.config.dictConfig` 的显式日志初始化
- 带前缀对齐的多行日志格式化
- 可选的彩色输出
- 基于环境变量的配置方式
- 面向多进程系统的 `stdout` / `stderr` 进程前缀
- `debug_once` / `info_once` / `warning_once` 辅助方法
- 延迟日志值求值和简单的耗时装饰器
- 面向多进程系统的 vLLM 风格进度处理

## 目录结构

- `logging_demo/bootstrap.py`: 日志初始化、环境变量解析、只打印一次的辅助方法
- `logging_demo/formatters.py`: 多行和带颜色的格式化器
- `logging_demo/process_prefix.py`: 为 `stdout` 和 `stderr` 添加进程信息前缀
- `logging_demo/progress.py`: 按行输出的进度条和后台百分比进度日志
- `logging_demo/utils.py`: `lazy` 和 `logtime`
- `demo.py`: 可直接运行的示例

## 为什么这些设计值得复用

### 1. 让日志初始化和业务代码分离

这里复用的模式是：

- 由一个地方统一构建 logging 配置
- 业务代码只调用 `init_logger(__name__)`
- 运行时开关来自环境变量，而不是散落在各处的条件分支

这样可以让业务代码保持简洁，也更容易覆盖和调整日志行为。

### 2. 把格式化视为展示层问题

格式化器负责处理：

- 文件名和行号格式
- Debug 模式下的路径缩短
- 多行对齐
- 颜色输出

业务代码不需要关心一条日志是单行还是多行。

### 3. 把进程前缀和 logger 本体解耦

进程前缀包装器工作在 stream 层，而不是 logger 层，这使它适用于下面这些场景：

- `multiprocessing`
- worker 池
- 基于子进程的服务
- logger 输出和原始 `print()` 混用的场景

### 4. 减少日志噪音，同时保留关键信号

`info_once()` / `warning_once()` 看起来很小，但在长时间运行的系统里很实用。
它们可以让重要配置或降级信息保持可见，同时避免无休止重复。

### 5. 把进度条当作一种特殊的日志问题

vLLM 在多进程系统里并不依赖默认的 `tqdm` 动画行为。这里复用的思路是：

- 只在一个代表性进程上显示可见进度条
- 优先使用按行输出，而不是基于回车覆盖的动画进度条
- 对不适合进度条的后台任务，使用粗粒度百分比日志

这些思路都实现于 `logging_demo/progress.py`。

## 快速开始

使用 `uv` 安装并同步项目环境：

```bash
uv sync
```

```python
from pathlib import Path

from logging_demo import LoggingSettings, configure_logging, decorate_logs, init_logger

settings = LoggingSettings.from_env("APP")
configure_logging("app", settings=settings, root_dir=Path.cwd())
decorate_logs("APIServer")

logger = init_logger("app.server")
logger.info("service started")
```

进度条示例：

```python
from logging_demo import PercentProgressLogger, progress

for _ in progress(
    range(5),
    desc="Loading checkpoint shards",
    only_primary=True,
    process_rank=0,
):
    ...

with PercentProgressLogger(logger, "Background prefetch", total=10) as tracker:
    for _ in range(10):
        tracker.update()
```

## 环境变量

默认情况下，`LoggingSettings.from_env("APP")` 会读取这些变量：

- `APP_CONFIGURE_LOGGING=0|1`
- `APP_LOG_LEVEL=DEBUG|INFO|WARNING|ERROR|CRITICAL`
- `APP_LOG_STREAM=stdout|stderr`
- `APP_LOG_PREFIX=<prefix>`
- `APP_LOG_COLOR=auto|0|1`
- `APP_LOG_CONFIG_PATH=/path/to/logging.json`

如果你想用别的前缀，把 `from_env("APP")` 改成其他值即可，比如
`from_env("MY_SERVICE")`。

## 运行 Demo

在当前目录执行：

```bash
uv run python demo.py
```

如果想打开 Debug 日志并强制启用颜色输出：

```bash
DEMO_LOG_LEVEL=DEBUG DEMO_LOG_COLOR=1 uv run python demo.py
```

当前 demo 还演示了两种进度输出方式：

- 适合带前缀多进程输出的按行 `tqdm` 进度条
- 不适合动画条场景下的后台百分比日志器

## 构建打包

使用下面的命令构建 wheel 和源码分发包：

```bash
uv build
```
