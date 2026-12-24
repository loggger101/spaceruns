"""The detached driver `runs.py start` leaves running: the queue, one job a
cell, and the memory watcher beside it.

Not a command.  The run and its folders come from the environment, because
quietqueue starts a script with no arguments; and its name is unlike the old
economicspace runner's, so neither takes the other for itself.
"""
import sys

from runs import drive

if __name__ == "__main__":
    sys.exit(drive())
