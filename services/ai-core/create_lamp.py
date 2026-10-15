import rhinoscriptsyntax as rs

def create_lamp():
    rs.EnableRedraw(False)
    
    # 1. Base: Wide circular base cylinder
    base = rs.AddCylinder([0, 0, 0], 15.0, 50.0)
    
    # 2. Stem: Slender vertical shaft cylinder
    stem = rs.AddCylinder([0, 0, 15.0], 180.0, 6.0)
    
    # 3. Shade: Conical lampshade
    shade = rs.AddCone([0, 0, 160.0], 65.0, 48.0, cap=True)
    
    # Group the lamp components
    lamp_objects = [base, stem, shade]
    group_name = rs.AddGroup("ProceduralLamp")
    rs.AddObjectsToGroup(lamp_objects, group_name)
    
    rs.EnableRedraw(True)
    rs.ZoomExtents()
    print("Lamp geometry created successfully in Rhino.")

if __name__ == '__main__':
    create_lamp()
