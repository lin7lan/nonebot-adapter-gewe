from nonebot import exception as nb


class ActionFailed(nb.ActionFailed):
    def __init__(self, api: str, ret: int, msg: str):
        super().__init__("GeWe", api, ret, msg)
        self.api, self.ret, self.msg = api, ret, msg

    def __str__(self) -> str:
        return f"{self.api} ({self.ret}): {self.msg}"


class NetworkError(nb.NetworkError):
    def __init__(self, api: str):
        super().__init__("GeWe", api)


class ApiNotAvailable(nb.ApiNotAvailable):
    def __init__(self, api: str):
        super().__init__("GeWe", api)
