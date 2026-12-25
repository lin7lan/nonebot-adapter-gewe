from nonebug import NONEBOT_INIT_KWARGS, NONEBOT_START_LIFESPAN


def pytest_configure(config):
    config.stash[NONEBOT_START_LIFESPAN] = False
    config.stash[NONEBOT_INIT_KWARGS] = {
        "driver": "~fastapi+~httpx",
        "_env_file": None,
        "gewe_group_debounce": 0.01,
        "gewe_media_url": "http://test",
        "gewe_bots": [],
        "nickname": {"小助手"},
    }
