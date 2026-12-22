# Persistence

A live boot forgets changes at reboot, including a changed password. Persistence is optional, encrypted (LUKS2) and always created by the user with `nightmare-persist`. It never partitions or formats a disk on its own, refuses to overwrite files, refuses devices that are mounted, hold signatures or a partition table, and needs a typed confirmation. `--dry-run` shows the plan. Integrating the opened container with the live system (overlay of /home or similar) is not implemented yet.
