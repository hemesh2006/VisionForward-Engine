import os
import cv2
from tkinter import filedialog, messagebox
import tkinter as tk

def extract_frames_per_second():
    # Hide the main tkinter window
    root = tk.Tk()
    root.withdraw()

    # 1. Select the Video File
    video_path = filedialog.askopenfilename(
        title="Select Trading Video File",
        filetypes=[("Video Files", "*.mp4 *.avi *.mov *.mkv")]
    )
    
    if not video_path:
        print("No video selected. Exiting.")
        return

    # 2. Open the video using OpenCV
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        messagebox.showerror("Error", "Could not open the video file.")
        return

    # Get video properties
    fps = cap.get(cv2.CAP_PROP_FPS)      # Frames per second of the original video
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if fps == 0:
        messagebox.showerror("Error", "Could not determine video FPS.")
        return

    # 3. Create a strict new output folder next to the video
    video_dir = os.path.dirname(video_path)
    video_filename = os.path.splitext(os.path.basename(video_path))[0]
    output_folder = os.path.join(video_dir, f"{video_filename}_extracted_frames")
    
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    print(f"Original Video FPS: {fps}")
    print(f"Creating frames folder at: {output_folder}")
    print("Processing video... Please wait.")

    frame_count = 0
    saved_count = 0

    # Calculate frame interval (e.g., if video is 30 FPS, we pick every 30th frame)
    frame_interval = round(fps) 

    while True:
        ret, frame = cap.read()
        if not ret:
            break # End of video reached

        # Strictly grab the frame exactly at the 1-second interval marks
        if frame_count % frame_interval == 0:
            # Format filename to keep them perfectly ordered (e.g., frame_0001.png)
            img_name = f"frame_{saved_count:04d}.png"
            img_path = os.path.join(output_folder, img_name)
            
            # Save the raw image matrix directly without any compression artifact mess (.png format)
            cv2.imwrite(img_path, frame)
            saved_count += 1

        frame_count += 1

    # Release resources cleanly
    cap.release()
    
    success_msg = f"Done! Extracted {saved_count} frames.\nSaved cleanly inside folder:\n{output_folder}"
    print(success_msg)
    messagebox.showinfo("Extraction Complete", success_msg)

if __name__ == "__main__":
    extract_frames_per_second()