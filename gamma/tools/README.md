# Autonomous Path Viewer

This standalone Python 3.10+ desktop program previews the approximate route
from a robot `.rtn` routine or a `RECORDED_AUTON_V1` recording text file. It
uses only Python's standard library.

Run from this directory:

```text
py -3 auton_path_viewer.py
```

Choose a routine in the file dialog, or pass one directly:

```text
py -3 auton_path_viewer.py path\to\routine.rtn
```

For `.rtn` routines, `ALIGN : ANG <degrees>` sets the absolute heading and
`TRAVEL : DIST <inches>` moves along that heading. Omitted values retain the
last value for that action type. Other parameters, such as `KBAT`, do not
affect the plotted geometry.

For `RECORDED_AUTON_V1` files, the viewer reconstructs the path from recorded
odometry deltas and headings, like the robot replay path builder. The axes use
the raw odometry centidegree units from the file. Recorded paths are estimates
and may reflect sensor drift or wheel slip.

Run parser tests with:

```text
py -3 -m unittest discover -s tools -p "test_*.py"
```
