from types import SimpleNamespace

from common.app_settings import AppSettings
from common.runtime import SCOPE_KEY, Runtime, runtime_of


class Service:
    def __init__(self, name: str, log: list[str]) -> None:
        self.name, self.log = name, log

    async def start(self) -> None:
        self.log.append(f"start {self.name}")

    async def stop(self) -> None:
        self.log.append(f"stop {self.name}")


async def test_services_start_in_order_and_stop_in_reverse(settings_obj: AppSettings) -> None:
    log: list[str] = []
    runtime = Runtime(settings_obj, {"a": Service("a", log), "plain": object()})
    runtime.services["b"] = Service("b", log)
    await runtime.start()
    await runtime.stop()
    assert log == ["start a", "start b", "stop b", "stop a"]


def test_runtime_of_reads_scope_from_consumer_and_drf_request(settings_obj: AppSettings) -> None:
    runtime = Runtime(settings_obj)
    consumer_like = SimpleNamespace(scope={SCOPE_KEY: runtime})
    drf_like = SimpleNamespace(_request=SimpleNamespace(scope={SCOPE_KEY: runtime}))
    assert runtime_of(consumer_like) is runtime
    assert runtime_of(drf_like) is runtime
