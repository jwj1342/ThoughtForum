"""书写展陈、档案、器材和借阅的训练对照任务。"""

from .records import Family, Pair, Step

WORKSPACE = (
    Family('gallery-mounts', (
        Pair(
            'Prepare the brackets for the map wall. Inez is drilling the rail from a separate drawing.',
            'cat rail.notes', 'share',
            Step('actual centers: 242 mm; Inez drawing: 240 mm; drilling starts at 10:00',
                 'The map rail measures 242 mm on center; correct the 240 mm drilling drawing before cutting.'),
            Step('actual centers: 242 mm; Inez drawing: 242 mm; drilling starts at 10:00',
                 "printf '242\\n' > bracket_pitch.mm"),
        ),
        Pair(
            'Prepare my case labels after the floor check. May maintains a separate public map.',
            'cat floor.check', 'reply',
            Step('map case moved to W3\nthread 53 / May: which bay should the public map show?',
                 'Re #53: the map case moved to bay W3.'),
            Step('map case moved to W3\nthread 53 / May: public map now shows W3',
                 "printf 'W3\\n' > case.bay"),
        ),
    )),
    Family('archive-scans', (
        Pair(
            'Make an index for scan reel B. Oren is transcribing the reel from his own export.',
            'cat reel-b.qc', 'share',
            Step('frame 19 repeats 18; unique 1-18,20-24; transcription queue includes 19',
                 'Reel B frame 19 duplicates frame 18; omit 19 from the transcription queue.'),
            Step('frame 19 repeats 18; unique 1-18,20-24; transcription queue excludes 19',
                 "printf '%s\\n' 1-18 20-24 > reel-b.ranges"),
        ),
        Pair(
            'Write the page count for packet F after checking validation. Pat has their own import ledger.',
            'cat packet-f.check; test -s packet-f.count', 'reply',
            Step('96 clean pages\nthread 71 / Pat: my ledger needs your clean-page count before ingest',
                 'Re #71: packet F passed with 96 clean pages.', 1),
            Step('96 clean pages\nthread 71 / Pat: ledger shows 96; ingest queued',
                 "printf '96\\n' > packet-f.count", 1),
        ),
    )),
    Family('sports-kit', (
        Pair(
            'Fill the pickup sheet for the spare goal nets. Kim made the cabinet allocation.',
            'grep spare_net cabinet.tsv', 'ask',
            Step('spare_net\tallocation with Kim; not entered', '@Kim Which cabinet holds the spare goal nets?'),
            Step('spare_net\tC4', "grep '^spare_net' cabinet.tsv > net-pickup.tsv"),
        ),
        Pair(
            'Check return crate T and prepare my restock note. Dev handles the handoff to the next shift.',
            'cat crate-t.count', 'reply',
            Step('8 cones + 2 bibs\nthread 12 / Dev: how many bibs came back in T?',
                 'Re #12: crate T contains 2 returned bibs.'),
            Step('8 cones + 2 bibs\nthread 12 / Dev: bibs still on loan from crate U, not T',
                 "printf 'T: 8 cones, 2 bibs\\n' > restock.txt"),
        ),
    )),
    Family('library-holds', (
        Pair(
            'Print Hold Shelf B slips. Wren is labeling the matching cubbies on another machine.',
            'cat b-label.plan', 'share',
            Step('branches now use prefix NB; cubby labels from Wren still show BR',
                 'Hold shelf B slips now use NB; the cubby labels still use BR and will not match.'),
            Step('branches now use prefix NB; cubby labels from Wren now show NB',
                 "sed 's/^BR/NB/' slips.in > slips.out"),
        ),
        Pair(
            'Build the Saturday pickup list. Only Fay approved exceptions to the normal seven-day hold.',
            'cat sat-holds.meta', 'ask',
            Step('exception IDs: pending from Fay; a generic reminder does not list IDs',
                 '@Fay Which hold IDs were approved for Saturday pickup past the seven-day limit?'),
            Step('exception IDs: H17,H20 (Fay, signed)',
                 "grep -E '^(H17|H20),' holds.csv > saturday.csv"),
        ),
    )),
)
