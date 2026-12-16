"""Optional axe-core check. Supply a local, pinned development copy of axe.min.js."""

import sys
from pathlib import Path

from tests.visual import SCREENS, check, goto, local_server, market, open_panel, seed

TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]


def inspect(source):
    rows = market()
    with local_server(rows, lambda s: seed(s, rows)) as (b, url, t, _):
        p, errors, *_ = open_panel(b, url, t)
        p.evaluate(source.read_text())
        violations = set()
        count = 0
        for width in (1280, 390):
            p.set_viewport_size({"width": width, "height": 920})
            for theme in ("dark", "light"):
                p.evaluate("t=>applyTheme(t)", theme)
                for key in SCREENS:
                    goto(p, key)
                    check(p, key)
                    results = p.evaluate(
                        """async tags=> (await axe.run(document,{runOnly:{type:'tag',values:tags}})).violations.map(v=>[v.id,v.nodes[0].target,v.nodes[0].failureSummary])""",
                        TAGS,
                    )
                    count += 1
                    for code, target, info in results:
                        violation = code, str(target)
                        if violation not in violations:
                            print(
                                width, theme, key, code, target, info[:190], flush=True
                            )
                        violations.add(violation)
        print(
            "axe",
            p.evaluate("axe.version"),
            "views",
            count,
            "distinct flags",
            len(violations),
        )
        assert not errors, errors
        assert not violations, violations


if __name__ == "__main__":
    inspect(Path(sys.argv[1]))
