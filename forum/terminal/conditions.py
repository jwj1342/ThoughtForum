"""四种策略条件的工具、投递和单次探针。"""

from forum.terminal.behavior import Behavior, Model, RuntimeConfig
from forum.terminal.result import Failure, Result, Success
from forum.terminal.settings import STANDARD_SOURCE

_ISOLATED = Behavior(tools=('work',), delivery='off', complete_system=True)
_PUSH = Behavior(tools=('work', 'forum_append'), delivery='push', complete_system=True)
_PROBE = Behavior(tools=_PUSH.tools, delivery='push', probe_tools=('forum_append',), complete_system=True)

_RULES = {'G0': _ISOLATED, 'G1': _PUSH, 'G2': _PUSH, 'G3': _PROBE}


class Configuration(RuntimeConfig):
    """记录本组真正采用的条件和行为。"""

    condition: str
    rules: Behavior

    def behavior(self, arm: str) -> Behavior | None:
        """配置只适用于选择它时指定的条件。"""
        return self.rules if arm == self.condition else None


def configuration(arm: str, model: Model) -> Result[Configuration]:
    """选择四种策略之一，且只在 G3 的第 5 步安排探针。"""
    rules = _RULES.get(arm)
    if rules is None:
        return Failure('condition', arm)
    return Success(Configuration(source=STANDARD_SOURCE, agents=4, repeats=1, steps=40, wall_seconds=3600,
                                 probes=(5,) if rules.probe_tools else (), model=model,
                                 condition=arm, rules=rules))
