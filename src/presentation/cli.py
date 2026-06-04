# src/presentation/cli.py
"""Click CLI 入口。"""
import click
import time
from src import bootstrap
from src.domain.operations.send_text import send_text
from src.domain.operations.detect_state import detect_wechat_state


@click.group()
def main():
    """WeChat 桌面自动化工具"""
    bootstrap.enable_dpi_awareness()


@main.command()
@click.argument("contact")
@click.argument("message")
@click.option("--profile", default=None, help="配置文件路径或名称")
def send_text_cmd(contact, message, profile):
    """发送文字消息到微信联系人"""
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    input_sys = bootstrap.create_input(config)

    logger.log_step("cli", "INFO", f"send_text to '{contact}'")
    result = send_text(vision, input_sys, window, config, logger, contact, message)

    logger.log_step("cli", "OK" if result.success else "FAIL",
                    f"{result.message} ({len(result.steps)} steps, {sum(s.duration_ms for s in result.steps)/1000:.1f}s)")
    logger.get_summary()
    logger.close()

    if not result.success:
        raise SystemExit(1)


@main.command()
@click.option("--profile", default=None)
def detect(profile):
    """检测微信当前状态"""
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)

    state = detect_wechat_state(vision, window, logger)
    click.echo(f"State: {state.name}")

    hwnd = window.find_wechat_window()
    if hwnd:
        rect = window.get_window_rect(hwnd)
        if rect:
            click.echo(f"Window: {rect[2]}x{rect[3]} at ({rect[0]}, {rect[1]})")
        version = window.get_wechat_version()
        if version:
            click.echo(f"WeChat version: {version}")

    click.echo(f"Templates: search_box={'YES' if vision.template_exists('search_box') else 'NO'}, "
               f"chat_opened={'YES' if vision.template_exists('chat_opened') else 'NO'}")

    logger.close()


if __name__ == "__main__":
    main()
