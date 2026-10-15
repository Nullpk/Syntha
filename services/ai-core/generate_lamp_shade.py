import rhinoscriptsyntax as rs
import math

# Step 3: Generate Lamp Shade and Diffuser
# Create a modern conical/dome lamp shade and internal bulb holder socket

print('Generating Lamp Shade and Diffuser...')

# Base center point on top of stem (assuming stem top is at Z = 250)
base_pt = [0, 0, 250]

# 1. Bulb Holder Socket
socket_base = [0, 0, 250]
socket_top = [0, 0, 290]
socket_cyl = rs.AddCylinder(rs.CreateLine(socket_base, socket_top), 20)

# 2. Lamp Shade (Conical / Modern flared profile)
# We can create a revolved surface or loft between circles
shade_bottom_center = [0, 0, 200]
shade_top_center = [0, 0, 320]

# Create shade outer profile using a truncated cone or loft
bottom_circle = rs.AddCircle(shade_bottom_center, 150)
top_circle = rs.AddCircle(shade_top_center, 40)
shade_loft = rs.AddLoftSrf([bottom_circle, top_circle])

# 3. Diffuser (Spherical or flat disc at the bottom opening)
diffuser_center = [0, 0, 205]
diffuser_disc = rs.AddSphere(diffuser_center, 145)

print('Lamp shade and diffuser successfully generated in Rhino.')
