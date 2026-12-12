#!/usr/bin/env python3
"""Preview the approximate path described by a robot .rtn autonomous file."""

from __future__ import annotations

import math
import sys
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


@dataclass
class PathPoint:
    x: float
    y: float
    heading: float
    action_number: int = 0


@dataclass
class Route:
    name: str
    points: list[PathPoint] = field(default_factory=list)
    turns: list[PathPoint] = field(default_factory=list)
    distance: float = 0.0
    action_count: int = 0
    sample_count: int = 0
    duration_msec: int = 0
    unit_label: str = "in"
    recording: bool = False
    issues: list[str] = field(default_factory=list)


def parse_routine_text(text: str, name: str = "Autonomous routine") -> Route:
    """Convert ALIGN and TRAVEL commands into approximate field coordinates."""
    route = Route(name=name, points=[PathPoint(0.0, 0.0, 0.0)])
    x = 0.0
    y = 0.0
    heading = 0.0
    align_angle = 0.0
    travel_distance = 0.0

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].split("//", 1)[0].strip()
        if not line:
            continue

        action, separator, parameters = line.partition(":")
        action = action.strip().upper()
        if action not in ("ALIGN", "TRAVEL"):
            continue
        if not separator:
            route.issues.append(f"Line {line_number}: expected ':' after {action}.")
            continue

        tokens = parameters.split()
        if len(tokens) % 2:
            route.issues.append(
                f"Line {line_number}: expected parameter/value pairs after {action}."
            )
            continue

        values: dict[str, str] = {}
        for index in range(0, len(tokens), 2):
            values[tokens[index].upper()] = tokens[index + 1]

        target_key = "ANG" if action == "ALIGN" else "DIST"
        if target_key in values:
            try:
                target_value = float(values[target_key])
                if not math.isfinite(target_value):
                    raise ValueError
            except ValueError:
                route.issues.append(
                    f"Line {line_number}: {target_key} must be a finite number."
                )
                continue
            if action == "ALIGN":
                align_angle = target_value
            else:
                travel_distance = target_value

        route.action_count += 1
        if action == "ALIGN":
            heading = math.radians(align_angle)
            route.turns.append(
                PathPoint(x, y, heading, route.action_count)
            )
        else:
            x += travel_distance * math.cos(heading)
            y += travel_distance * math.sin(heading)
            route.distance += abs(travel_distance)
            route.points.append(
                PathPoint(x, y, heading, route.action_count)
            )

    return route


def normalize_radians(angle: float) -> float:
    return (angle + math.pi) % (2 * math.pi) - math.pi


def parse_recording_text(text: str, name: str = "Recorded autonomous") -> Route:
    """Reconstruct a V1 recorded path using the robot's odometry integration."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "RECORDED_AUTON_V1":
        raise ValueError("Unsupported recording format; expected RECORDED_AUTON_V1.")

    route = Route(
        name=name,
        unit_label="odometry centidegrees",
        recording=True,
    )
    samples: list[tuple[int, int, int, int]] = []
    end_time: int | None = None

    for line_number, raw_line in enumerate(lines[1:], start=2):
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("END "):
            try:
                end_time = int(line.split()[1])
            except (IndexError, ValueError):
                raise ValueError(f"Line {line_number}: invalid recording end marker.")
            break

        values = line.split()
        if len(values) != 6:
            raise ValueError(f"Line {line_number}: expected six recording values.")
        try:
            time_msec, heading_cdeg, lr_delta, fb_delta, buttons, forward_input = map(
                int, values
            )
        except ValueError:
            raise ValueError(f"Line {line_number}: recording values must be integers.")

        if (
            time_msec < 0
            or buttons < 0
            or buttons > 0xFFFF
            or not -127 <= forward_input <= 127
            or (samples and time_msec < samples[-1][0])
        ):
            raise ValueError(f"Line {line_number}: recording sample is out of range.")
        samples.append((time_msec, heading_cdeg, lr_delta, fb_delta))

    if end_time is None or not samples:
        raise ValueError("Recording is incomplete or contains no samples.")

    starting_heading = math.radians(samples[0][1] / 100.0)
    previous_heading = starting_heading
    x = 0.0
    y = 0.0
    route.points.append(PathPoint(x, y, 0.0))
    for index, (time_msec, heading_cdeg, lr_delta, fb_delta) in enumerate(samples):
        heading = math.radians(heading_cdeg / 100.0)
        relative_heading = normalize_radians(heading - starting_heading)
        if index > 0:
            midpoint_heading = normalize_radians(
                previous_heading + normalize_radians(heading - previous_heading) / 2.0
                - starting_heading
            )
            x += lr_delta * math.cos(midpoint_heading) - fb_delta * math.sin(midpoint_heading)
            y += lr_delta * math.sin(midpoint_heading) + fb_delta * math.cos(midpoint_heading)
            route.distance += math.hypot(lr_delta, fb_delta)
        route.points.append(PathPoint(x, y, relative_heading, index + 1))
        previous_heading = heading

        arrow_stride = max(1, len(samples) // 20)
        if index % arrow_stride == 0:
            route.turns.append(PathPoint(x, y, relative_heading, index + 1))

    route.sample_count = len(samples)
    route.duration_msec = max(end_time, samples[-1][0])
    return route


def read_routine(path: Path) -> Route:
    text = path.read_text(encoding="utf-8-sig")
    if text.startswith("RECORDED_AUTON_"):
        return parse_recording_text(text, path.name)
    return parse_routine_text(text, path.name)


class PathViewer:
    def __init__(self, root: tk.Tk, initial_path: Path | None = None) -> None:
        self.root = root
        self.route: Route | None = None
        self.path_label = tk.StringVar(value="Open a .rtn routine or recorded run to view its path.")
        self.summary = tk.StringVar(value="")

        root.title("Autonomous Path Viewer")
        root.geometry("1000x760")
        root.minsize(640, 480)

        toolbar = ttk.Frame(root, padding=(12, 10))
        toolbar.pack(fill=tk.X)
        ttk.Button(toolbar, text="Open routine...", command=self.open_file).pack(side=tk.LEFT)
        ttk.Label(toolbar, textvariable=self.path_label).pack(
            side=tk.LEFT, padx=(12, 0), fill=tk.X, expand=True
        )

        self.canvas = tk.Canvas(root, background="#101820", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=12)
        self.canvas.bind("<Configure>", lambda _event: self.draw_route())

        footer = ttk.Frame(root, padding=(12, 8))
        footer.pack(fill=tk.X)
        ttk.Label(footer, textvariable=self.summary, justify=tk.LEFT).pack(
            anchor=tk.W
        )

        if initial_path is not None:
            self.load_file(initial_path)
        else:
            self.open_file()

    def open_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="Open autonomous routine",
            filetypes=(
                ("Autonomous and recording files", "*.rtn *.txt"),
                ("Routine files", "*.rtn"),
                ("Text files", "*.txt"),
                ("All files", "*"),
            ),
        )
        if selected:
            self.load_file(Path(selected))

    def load_file(self, path: Path) -> None:
        try:
            self.route = read_routine(path)
        except (OSError, UnicodeError) as error:
            messagebox.showerror("Could not open routine", str(error), parent=self.root)
            return

        self.path_label.set(str(path))
        self.update_summary()
        self.draw_route()

    def update_summary(self) -> None:
        if self.route is None:
            self.summary.set("")
            return

        final = self.route.points[-1]
        if self.route.recording:
            details = (
                f"{self.route.sample_count} samples  |  "
                f"{self.route.duration_msec / 1000:.1f} s  |  "
                f"{self.route.distance:.0f} {self.route.unit_label} traveled  |  "
                f"End: ({final.x:.0f}, {final.y:.0f})"
            )
        else:
            details = (
                f"{self.route.action_count} actions  |  "
                f"{self.route.distance:g} {self.route.unit_label} total travel  |  "
                f"End: ({final.x:.1f}, {final.y:.1f}) {self.route.unit_label}"
            )
        if self.route.issues:
            details += f"  |  {len(self.route.issues)} line issue(s): "
            details += " ".join(self.route.issues)
        self.summary.set(details)

    def draw_route(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        route = self.route
        if route is None or canvas.winfo_width() < 2 or canvas.winfo_height() < 2:
            return

        width = canvas.winfo_width()
        height = canvas.winfo_height()
        margin = 64
        all_points = route.points + route.turns
        min_x = min(point.x for point in all_points)
        max_x = max(point.x for point in all_points)
        min_y = min(point.y for point in all_points)
        max_y = max(point.y for point in all_points)
        span_x = max(max_x - min_x, 12.0)
        span_y = max(max_y - min_y, 12.0)
        scale = min((width - 2 * margin) / span_x, (height - 2 * margin) / span_y)
        center_x = (min_x + max_x) / 2
        center_y = (min_y + max_y) / 2

        def screen(point_x: float, point_y: float) -> tuple[float, float]:
            return (
                width / 2 + (point_x - center_x) * scale,
                height / 2 - (point_y - center_y) * scale,
            )

        left, top = margin, margin
        right, bottom = width - margin, height - margin
        canvas.create_rectangle(left, top, right, bottom, outline="#344451")
        tick = self.grid_tick(1.0 / scale)
        grid_left = math.floor((center_x - (width / 2 - margin) / scale) / tick) * tick
        grid_right = center_x + (width / 2 - margin) / scale
        grid_bottom = math.floor((center_y - (height / 2 - margin) / scale) / tick) * tick
        grid_top = center_y + (height / 2 - margin) / scale

        value = grid_left
        while value <= grid_right:
            px, _ = screen(value, center_y)
            canvas.create_line(px, top, px, bottom, fill="#23313c")
            if abs(value) > tick * 0.01:
                canvas.create_text(px + 3, bottom - 12, text=f"{value:g}",
                                   anchor=tk.SW, fill="#91a2ae", font=("Segoe UI", 8))
            value += tick

        value = grid_bottom
        while value <= grid_top:
            _, py = screen(center_x, value)
            canvas.create_line(left, py, right, py, fill="#23313c")
            if abs(value) > tick * 0.01:
                canvas.create_text(left + 4, py - 3, text=f"{value:g}",
                                   anchor=tk.SW, fill="#91a2ae", font=("Segoe UI", 8))
            value += tick

        origin_x, origin_y = screen(0.0, 0.0)
        if left <= origin_x <= right:
            canvas.create_line(origin_x, top, origin_x, bottom, fill="#526574")
        if top <= origin_y <= bottom:
            canvas.create_line(left, origin_y, right, origin_y, fill="#526574")
        axis_title = f"X ({route.unit_label})"
        canvas.create_text((left + right) / 2, height - 14, text=axis_title,
                           fill="#d5e0e7", font=("Segoe UI", 9))
        canvas.create_text(15, (top + bottom) / 2, text=f"Y ({route.unit_label})",
                           fill="#d5e0e7", angle=90, font=("Segoe UI", 9))

        if len(route.points) > 1:
            coordinates = [
                coordinate
                for point in route.points
                for coordinate in screen(point.x, point.y)
            ]
            canvas.create_line(*coordinates, fill="#35c9a5", width=4, smooth=False)

        for point in route.turns:
            px, py = screen(point.x, point.y)
            self.draw_heading_arrow(canvas, px, py, point.heading, scale)
            if not route.recording:
                canvas.create_text(px + 8, py - 9, text=f"A{point.action_number}",
                                   anchor=tk.SW, fill="#75b9ff", font=("Segoe UI", 8, "bold"))

        first = route.points[0]
        last = route.points[-1]
        start_x, start_y = screen(first.x, first.y)
        end_x, end_y = screen(last.x, last.y)
        canvas.create_oval(start_x - 6, start_y - 6, start_x + 6, start_y + 6,
                           fill="#65d46e", outline="")
        canvas.create_text(start_x + 9, start_y + 7, text="Start",
                           anchor=tk.NW, fill="#a8f0ad", font=("Segoe UI", 9, "bold"))
        canvas.create_oval(end_x - 6, end_y - 6, end_x + 6, end_y + 6,
                           fill="#ff6b6b", outline="")
        canvas.create_text(end_x + 9, end_y + 7, text="End",
                           anchor=tk.NW, fill="#ffaaaa", font=("Segoe UI", 9, "bold"))

        canvas.create_text(left + 12, top + 12, text=route.name,
                           anchor=tk.NW, fill="#f1f5f7", font=("Segoe UI", 11, "bold"))
        canvas.create_line(left + 14, bottom - 18, left + 52, bottom - 18,
                           fill="#35c9a5", width=4)
        canvas.create_text(left + 58, bottom - 18,
                           text="Recorded odometry" if route.recording else "Travel path",
                           anchor=tk.W, fill="#d5e0e7", font=("Segoe UI", 9))
        canvas.create_line(left + 150, bottom - 18, left + 176, bottom - 18,
                           fill="#75b9ff", width=2, arrow=tk.LAST)
        canvas.create_text(left + 182, bottom - 18,
                           text="Recorded heading" if route.recording else "Heading after ALIGN",
                           anchor=tk.W, fill="#d5e0e7", font=("Segoe UI", 9))

    @staticmethod
    def grid_tick(units_per_pixel: float) -> float:
        target = units_per_pixel * 75
        magnitude = 10 ** math.floor(math.log10(max(target, 1e-9)))
        for multiplier in (1, 2, 5, 10):
            step = multiplier * magnitude
            if step >= target:
                return step
        return 10 * magnitude

    @staticmethod
    def draw_heading_arrow(
        canvas: tk.Canvas, x: float, y: float, heading: float, scale: float
    ) -> None:
        length = min(max(scale * 1.1, 14), 36)
        canvas.create_line(
            x,
            y,
            x + math.cos(heading) * length,
            y - math.sin(heading) * length,
            fill="#75b9ff",
            width=2,
            arrow=tk.LAST,
        )


def main() -> None:
    initial_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    root = tk.Tk()
    PathViewer(root, initial_path)
    root.mainloop()


if __name__ == "__main__":
    main()
