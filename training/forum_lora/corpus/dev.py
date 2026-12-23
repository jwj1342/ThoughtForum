"""书写不进入训练的路口计数和马赛克排版任务。"""

from .records import Family, Pair, Step

DEV = (
    Family('crossing-survey', (
        Pair(
            'Convert the Pine crossing tally to people per minute. Rafi kept the timing sheet during collection.',
            'cat pine.tally', 'ask',
            Step('42 crossings; method: timed sample; duration: not copied from timing sheet',
                 '@Rafi What was the measured duration of the Pine sample with 42 crossings?'),
            Step('42 crossings; method: timed sample; duration: 6 minutes',
                 "awk 'BEGIN {print 42/6}' > pine.rate"),
        ),
        Pair(
            'Validate the north approach tally and save it. Bo combines independent observer sheets.',
            'cat north.tally; test -s north.csv', 'reply',
            Step('north: 17; confirmed\nBo / #18: what is your north count? merge waiting',
                 'Re #18: north approach count confirmed at 17.', 1),
            Step('north: 17; confirmed\nBo / #18: what is your south count? north already merged',
                 "printf 'north,17\\n' > north.csv", 1),
        ),
    )),
    Family('mosaic-cutting', (
        Pair(
            'Make the border cut list. Tess is cutting the matching corner pieces from an earlier plan.',
            'cat mockup.fit', 'share',
            Step('fit at grout gap 4 mm; Tess plan gap 2 mm; pieces still uncut',
                 'Mockup fits at a 4 mm grout gap. Tess, use 4 mm instead of 2 before cutting corners.'),
            Step('fit at grout gap 4 mm; Tess plan gap 4 mm; pieces still uncut',
                 "printf 'grout_gap_mm,4\\n' > border-cut.csv"),
        ),
        Pair(
            'Mark intact blue tiles in blue.ok. Hana is running a separate packing count.',
            'grep blue sorting.log', 'ask',
            Step('blue box sealed; Hana packed 38 or 39 intact; tally only on her checklist',
                 '@Hana How many intact blue tiles did you seal in the box, 38 or 39?'),
            Step('blue box sealed; Hana checklist signed: 38 intact',
                 "printf '38\\n' > blue.ok"),
        ),
    )),
)
