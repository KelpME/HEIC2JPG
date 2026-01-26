#!/usr/bin/env python3
"""Convert PNG icon to Windows ICO format for HEIC to JPEG Converter."""
from PIL import Image
import os

def create_icon():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.join(script_dir, '..')
    
    png_path = os.path.join(project_dir, 'public', 'icon.png')
    icon_path = os.path.join(project_dir, 'app.ico')
    
    if not os.path.exists(png_path):
        raise FileNotFoundError(f"Icon source not found: {png_path}")
    
    # Open the source PNG
    with Image.open(png_path) as img:
        # Convert to RGBA if needed
        if img.mode != 'RGBA':
            img = img.convert('RGBA')
        
        # Create multiple sizes for the ICO
        sizes = [16, 32, 48, 64, 128, 256]
        images = []
        
        for size in sizes:
            resized = img.resize((size, size), Image.Resampling.LANCZOS)
            images.append(resized)
        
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
