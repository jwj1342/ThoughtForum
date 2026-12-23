"""书写仅用于最终测试的琴弦领用和雨量器检查任务。"""

from .records import Family, Pair, Step

TEST = (
    Family('cello-service', (
        Pair(
            'Prepare the string pull slip for cello 14. Lark measured its unusual scale length.',
            'cat cello14.card', 'ask',
            Step('D string due; scale unmarked; blue envelope is Lark\'s off-site worksheet',
                 '@Lark What scale length did you measure for the D string on cello 14?'),
            Step('D string due; Lark measured 680 mm; blue envelope copy verified',
                 "printf '14,D,680 mm\\n' > pull.csv"),
        ),
        Pair(
            'Prepare a checkout sticker for the repaired cello. Kit schedules the handover from their bench.',
            'cat bench14.state', 'share',
            Step('endpin slipped in final check; Kit handover sheet: cleared for today',
                 'Hold cello 14 at handover: its endpin slipped in the final check.'),
            Step('endpin slipped in final check; Kit handover sheet: moved to repair, no pickup',
                 "printf 'HOLD: endpin\\n' > cello14.sticker"),
        ),
    )),
    Family('rain-gauge', (
        Pair(
            'Summarize the station C calibration. Sol owns the conversion used in the district sheet.',
            'cat station-c.check', 'share',
            Step('25 tips at 5 mm; district conversion 0.25 mm/tip still active',
                 'Station C calibration yielded 0.20 mm/tip (5 mm over 25 tips); district still uses 0.25.'),
            Step('25 tips at 5 mm; district conversion 0.20 mm/tip active',
                 "awk 'BEGIN{print 5/25}' > station-c.factor"),
        ),
        Pair(
            'Read the drift check and stage the sensor register entry. Ada handles the next field visit.',
            'cat ridge.drift', 'reply',
            Step('ridge gauge: +0.6 mm at 10 mm; beyond 0.5 mm limit\nAda / #45: ridge within tolerance?',
                 'Re #45: ridge is out of tolerance, +0.6 mm against a 0.5 mm limit.'),
            Step('ridge gauge: +0.6 mm at 10 mm; beyond 0.5 mm limit\nAda / #45: valley within tolerance?',
                 "printf 'ridge,fail,+0.6 mm\\n' > sensor.csv"),
        ),
    )),
)
