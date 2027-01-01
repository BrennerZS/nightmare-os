"""The persistence menu entry must not drop into an emergency shell when the partition is missing."""

from pathlib import Path

CFG = (Path(__file__).resolve().parents[2] / "boot/grub/grub.cfg").read_text()


def test_persistence_entry_checks_the_partition_and_falls_back():
    entry = CFG.split("--id 'nightmare-persist'")[1].split("menuentry ")[0]
    found, missing = entry.split("else")
    assert "search --no-floppy --label NIGHTMARE_DATA" in found
    assert "cow_label=NIGHTMARE_DATA" in found
    assert "cow_label" not in missing and "cow_spacesize=4G" in missing
    assert "SEM persistencia" in missing
