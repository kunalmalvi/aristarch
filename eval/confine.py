#!/usr/bin/env python3
"""Run a command in a Linux Landlock domain: confine.py [--write DIR]... -- COMMAND

Processes inside cannot read the memory or environment of processes outside.
With --write, files can be changed only under the listed folders; everything
else is read and run only.
"""
import ctypes
import os
import sys

libc = ctypes.CDLL(None, use_errno=True)
CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
PR_SET_NO_NEW_PRIVS, PATH_BENEATH = 38, 1
ALL_ACCESS = (1 << 14) - 1  # every file right in Landlock ABI 2, including rename across folders
READ_ACCESS = 1 | 4 | 8      # execute, read file, list folder


class Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def check(result):
    if result < 0:
        sys.exit(f"confine.py: Landlock failed: {os.strerror(ctypes.get_errno())}")
    return result


def allow(ruleset, path, access):
    rule = PathBeneath(access, os.open(path, os.O_PATH))
    check(libc.syscall(ADD_RULE, ruleset, PATH_BENEATH, ctypes.byref(rule), 0))


def confine(writable=None):
    ruleset = check(libc.syscall(CREATE_RULESET, ctypes.byref(Ruleset(ALL_ACCESS)),
                                 ctypes.sizeof(Ruleset), 0))
    allow(ruleset, "/", ALL_ACCESS if writable is None else READ_ACCESS)
    for path in writable or []:
        allow(ruleset, path, ALL_ACCESS)
    check(libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
    check(libc.syscall(RESTRICT_SELF, ruleset, 0))


if __name__ == "__main__":
    args, writable = sys.argv[1:], []
    while args[:1] == ["--write"] and len(args) > 1:
        writable, args = writable + [args[1]], args[2:]
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        sys.exit(__doc__)
    confine(writable or None)
    os.execvp(args[0], args)
