"""``python -m demos`` runs every demo in turn (wing_search first: validation_ladson reads its winners)."""
from . import grader_release, validation_ladson, wing_search

for m in (wing_search, validation_ladson, grader_release):
    print(f"\n===== {m.NAME} =====")
    m.main()
