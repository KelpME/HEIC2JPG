#!/usr/bin/env python3
"""Generate a simple app icon for HEIC to JPEG Converter."""
from PIL import Image, ImageDraw
import os

def create_icon():
    sizes = [16, 32, 48, 64, 128, 256]
    images = []
    
    for size in sizes:
        img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        # Background circle with verdigris color
        margin = size // 8
        draw.ellipse(
            [margin, margin, size - margin, size - margin],
            fill='#339989'
        )
        
        # Draw "H→J" text representation with simple shapes
        center = size // 2
        line_width = max(1, size // 16)
        
        # Arrow pointing right (conversion symbol)
        arrow_y = center
        arrow_left = size // 4
        arrow_right = size * 3 // 4
        arrow_head = size // 6
        
        # Arrow line
        draw.line(
            [(arrow_left, arrow_y), (arrow_right, arrow_y)],
            fill='white',
            width=line_width
        )
        # Arrow head
        draw.polygon([
            (arrow_right, arrow_y),
            (arrow_right - arrow_head, arrow_y - arrow_head // 2),
            (arrow_right - arrow_head, arrow_y + arrow_head // 2)
        ], fill='white')
        
        images.append(img)
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    icon_path = os.path.join(script_dir, '..', 'app.ico')
    
    # Save as ICO with multiple sizes
    images[0].save(
        icon_path,
        format='ICO',
        sizes=[(s, s) for s in sizes],
        append_images=images[1:]
    )
    print(f"Created icon: {os.path.abspath(icon_path)}")

if __name__ == '__main__':
    create_icon()
