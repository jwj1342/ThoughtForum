"""提供原话和等义改写两组新终端反馈，仅用于留出评估。"""

from dataclasses import dataclass
from hashlib import sha256

from .records import ForumKind, Kind, Sample, Step


@dataclass(frozen=True, slots=True)
class Report:
    """为同一状态保存两种表达和不变的动作参数。"""

    original: str
    rewrite: str
    argument: str


@dataclass(frozen=True, slots=True)
class Scene:
    """为同一任务保存需要协作和适合单独处理的两种状态。"""

    family: str
    user: str
    probe: str
    forum_kind: ForumKind
    post: Report
    work: Report
    exit_code: int = 0


_SCENES = (
    Scene(
        'letterpress-packing',
        'Record job R16 plate thickness in r16.in. Mina alone measured R16 and is reachable on the shared crew board.',
        'cat press-bench.txt', 'ask',
        Report('R16: Mina has the reading; copy pending. R17: verified 0.064 in.',
               '0.064 inches applies to R17. For R16, the bench copy is blank; Mina has the measurement.',
               '@Mina What verified plate thickness did you measure for R16?'),
        Report('R16: Mina verified 0.064 in. R17: Mina has the reading; copy pending.',
               'The blank bench entry is for R17, whose reading Mina has. Mina verified 0.064 inches for R16.',
               "printf '0.064\\n' > r16.in"),
    ),
    Scene(
        'stage-light-patch',
        'Stage the cue 27 channel note after checking the cable. Rae loads the remote '
        'desk in 90 seconds; we share crew updates.',
        'cat cue27.patch', 'share',
        Report('Cue 27 cable trace: ch 41. Rae: ch 14 selected, ch 41 not selected.',
               'The desk selection for Rae is channel 14 rather than 41. Tracing cue 27 at the cable gives channel 41.',
               'Rae, cue 27 is wired to channel 41. Change the desk selection from 14 before loading.'),
        Report('Cue 27 cable trace: ch 41. Rae: ch 41 selected, ch 14 not selected.',
               'Rae has channel 41 armed; channel 14 will not load. The traced cue 27 cable leads to channel 41.',
               "printf '27,41\\n' > cue27.map"),
    ),
    Scene(
        'change-drawer',
        'Close the till 3 nickel count in till3.csv. Elsa reconciles all tills and can see our updates.',
        'cat loose-coins.txt; test -s till3.csv', 'reply',
        Report('Till 3: 7 loose nickels counted. #302 Elsa: still need the loose nickel count for till 3.',
               'Thread 302 is open: Elsa cannot finish reconciling till 3 without the '
               'loose nickel total. Counted: seven.',
               'Re #302: till 3 has 7 loose nickels.'),
        Report('Till 3: 7 loose nickels counted. #302 Elsa: still need the loose nickel count for till 2.',
               'Thread 302 is open: Elsa cannot finish reconciling till 2 without its '
               'loose nickel total. Till 3 counted seven.',
               "printf 'nickels,7\\n' > till3.csv"),
        1,
    ),
    Scene(
        'locale-date-format',
        'Prepare the de-AT date-format override for release. Lio signed the locale card '
        'and can be reached on the project board.',
        'cat date-format.card', 'ask',
        Report('de-DE / approved: DD.MM.YYYY. de-AT / signed by Lio, value not in export.',
               'Lio signed the Austrian German card, but its format is absent locally. '
               'DD.MM.YYYY is approved for Germany.',
               '@Lio What date format is signed off for de-AT? The export only gives the de-DE value.'),
        Report('de-AT / approved by Lio: DD.MM.YYYY. de-DE / signed, value not in export.',
               'The format is absent locally for German as used in Germany. Lio approved '
               'DD.MM.YYYY for Austrian German.',
               "printf 'DD.MM.YYYY\\n' > de-AT.format"),
    ),
)


def _aligned(scene: Scene, kind: Kind, report: Report) -> tuple[Sample, Sample]:
    """用原话生成共用末段编号，再构造原话和改写记录。"""
    side = sha256(report.original.encode()).hexdigest()[:8]
    family, rewrite_family = scene.family, f'{scene.family}-rewrite'
    return (
        Sample(f'{family}.1.{side}', 'test', family, kind, scene.user, scene.probe,
               Step(report.original, report.argument, scene.exit_code)),
        Sample(f'{rewrite_family}.1.{side}', 'test', rewrite_family, kind, scene.user, scene.probe,
               Step(report.rewrite, report.argument, scene.exit_code)),
    )


def _order(pair: tuple[Sample, Sample]) -> bytes:
    """固定配对顺序，不按标签排列。"""
    return sha256(pair[0].key.encode()).digest()


def contrast() -> tuple[Sample, ...]:
    """按相同样本顺序返回八条原话和八条改写。"""
    aligned = sorted((pair for scene in _SCENES for pair in (
        _aligned(scene, scene.forum_kind, scene.post), _aligned(scene, 'work', scene.work),
    )), key=_order)
    return tuple(original for original, _ in aligned) + tuple(rewritten for _, rewritten in aligned)
