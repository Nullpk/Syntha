import rhinoscriptsyntax as rs
import math

# Clear selection
rs.UnselectAllObjects()

# Create Lamp Base (Weighted circular / sculptural conical base)
# We can create a profile curve in the XZ plane and revolve it around the Z axis.
base_points = [
    [0, 0, 0],
    [45, 0, 0],
    [35, 0, 15],
    [15, 0, 25],
    [10, 0, 120],
    [10, 0, 300],
    [0, 0, 300]
];

# Draw polyline profile
profile = rs.AddPolyline(base_points)

# Revolve around Z axis to create solid base and lower stem
axis_start = [0, 0, 0]
axis_end = [0, 0, 1]
revolve_surface = rs.RevolveCurve(profile, [axis_start, axis_end], 0, 360)

print('Lamp base and stem successfully generated via RhinoPython.')
