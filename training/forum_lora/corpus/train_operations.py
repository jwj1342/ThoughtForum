"""书写设备、餐饮、栽培和交通的训练对照任务。"""

from .records import Family, Pair, Step

OPERATIONS = (
    Family('cold-room', (
        Pair(
            'Build room7.cfg from the accepted compressor cut-in. Jules ran the only calibration.',
            'grep cut_in calibration.env', 'ask',
            Step('', '@Jules What cut-in temperature and unit passed calibration for room 7?', 1),
            Step('cut_in_c=3.5', "grep '^cut_in_c=' calibration.env > room7.cfg"),
        ),
        Pair(
            'Check room 7 sensor health before writing the service sheet. The night shift uses its own checkout.',
            'cat sensor.check', 'reply',
            Step('offset=-0.4 C; within tolerance\nthread 62 / Em: did room 7 pass?',
                 'Re #62: room 7 passed; its measured offset was -0.4 C.'),
            Step('offset=-0.4 C; within tolerance\nthread 62 / Em: copied the room 7 pass and offset.',
                 "printf 'room 7: pass (-0.4 C)\\n' > service.txt"),
        ),
    )),
    Family('bakery-costing', (
        Pair(
            'Prepare per-loaf costing. Sam keeps a separate workbook for the two-person price review.',
            'cat flour.invoice', 'share',
            Step('flour: $18 for 12 kg\nSam workbook: $18 for 15 kg (draft)',
                 'Use $1.50/kg flour in the review; the final invoice is $18 for 12 kg.'),
            Step('flour: $18 for 12 kg\nSam workbook: $18 for 12 kg (final)',
                 "printf 'flour,1.50\\n' > cost_per_kg.csv"),
        ),
        Pair(
            'Finalize the batch yield in yield.txt. Robin ran the bake trial; the shop preview needs an exact count.',
            'cat bake.summary', 'ask',
            Step('48 raw portions; broken-loaf tally kept by Robin; accepted total not recorded',
                 '@Robin How many of the 48 portions were saleable after the bake trial?'),
            Step('48 raw portions; 3 broken; remaining 45 accepted by Robin',
                 "printf '45\\n' > yield.txt"),
        ),
    )),
    Family('greenhouse-runoff', (
        Pair(
            'Set the east bench flow limit in east.limit. Noor signed off the catch-basin capacity.',
            'cat east.bench', 'ask',
            Step('pump limit: 9 L/min; basin label unreadable; signed capacity in Noor\'s notebook',
                 '@Noor What east-bench flow limit did you approve after measuring basin capacity?'),
            Step('pump limit: 9 L/min; Noor-approved basin limit: 6 L/min',
                 "printf '6\\n' > east.limit"),
        ),
        Pair(
            'Record zone C run time. Ellis is configuring the paired valve on another bench.',
            'cat catchcan.log', 'share',
            Step('target reached at 7 min; Ellis paired valve: scheduled 11 min; starts in 3 min',
                 'Zone C reached target at 7 min, not 11; shorten the paired valve before it starts.'),
            Step('target reached at 7 min; Ellis paired valve: verified 7 min; starts in 3 min',
                 "printf '7\\n' > zone_c.minutes"),
        ),
    )),
    Family('ferry-dispatch', (
        Pair(
            'Check the boarding register and prepare the departure tally. Dispatch tracks passenger count separately.',
            'cat dock.status', 'reply',
            Step('aboard 31; cleared after recount\nthread 24 / Lee: need confirmed headcount to clear dock',
                 'Re #24: recount confirmed 31 passengers aboard.'),
            Step('aboard 31; cleared after recount\nthread 24 / Lee: 31 confirmed, dock released',
                 "printf '31\\n' > departure.count"),
        ),
        Pair(
            'Update Pier D departure time. Veda has the signed revision if my copy is stale.',
            'cat pier-d.window', 'ask',
            Step('posted 14:10; signed revision exists but was not copied to dock terminal',
                 '@Veda What departure time replaces 14:10 on the signed Pier D revision?'),
            Step('posted 14:10; revision signed by Veda: 14:25',
                 "printf '14:25\\n' > pier-d.departure"),
        ),
    )),
)
