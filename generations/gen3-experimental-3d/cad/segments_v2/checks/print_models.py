"""Builds the parts standing as printed, for cad model dfm."""
import sys; sys.path.insert(0, __file__.replace("\\", "/").rsplit("/", 2)[0])
from segments import middle_print, head_print, tail_print
for m in (middle_print, head_print, tail_print):
    m()
