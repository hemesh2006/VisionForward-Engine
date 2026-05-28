import os
import csv
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

class FastCSVAnnotator:
    def __init__(self, root):
        self.root = root
        self.root.title("Advanced Chart Annotator (Fixed Center Zoom)")
        self.root.geometry("1100x850")
        self.root.configure(bg="#1e1e1e")
        
        # State Data Structures
        self.image_folder = ""
        self.image_list = []
        self.current_index = 0
        self.csv_path = ""
        self.annotations_dict = {} 
        self.selected_label = tk.StringVar(value="None")
        
        # Zoom Scaling Multiplier (1.0 = Default Standard Size)
        self.zoom_scale = 1.0
        self.base_width = 840
        self.base_height = 440
        
        self.create_widgets()
        self.bind_keyboard_shortcuts()

    def create_widgets(self):
        # Top Panel
        top_frame = tk.Frame(self.root, bg="#2d2d2d", pady=10)
        top_frame.pack(side=tk.TOP, fill=tk.X)
        
        load_btn = tk.Button(
            top_frame, text="📁 Open Dataset Folder", command=self.load_folder, 
            font=("Arial", 11, "bold"), bg="#28a745", fg="white", activebackground="#218838"
        )
        load_btn.pack(side=tk.LEFT, padx=20)
        
        self.status_label = tk.Label(
            top_frame, text="Load a directory to resume or start labeling.", 
            font=("Arial", 11), bg="#2d2d2d", fg="#cccccc"
        )
        self.status_label.pack(side=tk.LEFT, padx=10)

        # Right-side Zoom and Management Toolbar
        toolbar_frame = tk.Frame(self.root, bg="#252525", width=120)
        toolbar_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=5, pady=15)
        
        tk.Label(toolbar_frame, text="ZOOM", font=("Arial", 10, "bold"), bg="#252525", fg="white").pack(pady=(20, 5))
        
        zoom_in_btn = tk.Button(toolbar_frame, text="➕ Zoom In\n[ + ]", command=self.zoom_in, font=("Arial", 10), bg="#444", fg="white", width=10, height=2)
        zoom_in_btn.pack(pady=5)
        
        zoom_out_btn = tk.Button(toolbar_frame, text="➖ Zoom Out\n[ - ]", command=self.zoom_out, font=("Arial", 10), bg="#444", fg="white", width=10, height=2)
        zoom_out_btn.pack(pady=5)
        
        zoom_reset_btn = tk.Button(toolbar_frame, text="🔄 Reset\n[ * ]", command=self.zoom_reset, font=("Arial", 9), bg="#555", fg="white", width=10)
        zoom_reset_btn.pack(pady=5)
        
        tk.Label(toolbar_frame, text="MANAGE", font=("Arial", 10, "bold"), bg="#252525", fg="white").pack(pady=(40, 5))
        
        delete_btn = tk.Button(
            toolbar_frame, text="🗑️ DELETE\nIMAGE\n[Delete]", command=self.delete_current_image, 
            font=("Arial", 10, "bold"), bg="#dc3545", fg="white", activebackground="#bd2130", width=10, height=3
        )
        delete_btn.pack(pady=5)

        # Dynamic Colored Border Frame (Visual Feedback Container)
        self.border_frame = tk.Frame(self.root, bg="#3a3a3a", bd=10)
        self.border_frame.pack(expand=True, fill=tk.BOTH, padx=(20, 5), pady=15)
        
        # Scrollbars Setup
        self.hbar = tk.Scrollbar(self.border_frame, orient=tk.HORIZONTAL)
        self.hbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.vbar = tk.Scrollbar(self.border_frame, orient=tk.VERTICAL)
        self.vbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Canvas workspace mapped with Scrollbar hooks
        self.canvas = tk.Canvas(
            self.border_frame, bg="#121212", highlightthickness=0,
            xscrollcommand=self.hbar.set, yscrollcommand=self.vbar.set
        )
        self.canvas.pack(expand=True, fill=tk.BOTH)
        
        self.hbar.config(command=self.canvas.xview)
        self.vbar.config(command=self.canvas.yview)
        
        # Image object initialized using central anchoring layout geometry
        self.img_container = self.canvas.create_image(0, 0, anchor=tk.CENTER)

        # Bottom Control Panel
        control_frame = tk.LabelFrame(
            self.root, text=" Annotation Dashboard & Legend ", 
            font=("Arial", 11, "bold"), bg="#2d2d2d", fg="white", pady=10
        )
        control_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=15)
        
        # Navigation Buttons (Left Side)
        nav_frame = tk.Frame(control_frame, bg="#2d2d2d")
        nav_frame.pack(side=tk.LEFT, padx=15)
        
        self.prev_btn = tk.Button(nav_frame, text="⬅️ Prev", command=self.go_previous, font=("Arial", 11, "bold"), bg="#6c757d", fg="white", width=8, state=tk.DISABLED)
        self.prev_btn.pack(side=tk.LEFT, padx=5)
        
        self.next_btn = tk.Button(nav_frame, text="Next ➡️", command=self.go_next, font=("Arial", 11, "bold"), bg="#6c757d", fg="white", width=8, state=tk.DISABLED)
        self.next_btn.pack(side=tk.LEFT, padx=5)

        # Radio Indicators
        self.rb_buy = tk.Radiobutton(control_frame, text="🟢 BUY [1]", variable=self.selected_label, value="BUY", command=self.update_border_color, font=("Arial", 12, "bold"), indicatoron=0, width=12, selectcolor="#1e4620", bg="#3a3a3a", fg="white")
        self.rb_sell = tk.Radiobutton(control_frame, text="🔴 SELL [2]", variable=self.selected_label, value="SELL", command=self.update_border_color, font=("Arial", 12, "bold"), indicatoron=0, width=12, selectcolor="#5c1d1d", bg="#3a3a3a", fg="white")
        self.rb_risk = tk.Radiobutton(control_frame, text="🔵 RISK [3]", variable=self.selected_label, value="RISK", command=self.update_border_color, font=("Arial", 12, "bold"), indicatoron=0, width=12, selectcolor="#0f3d5c", bg="#3a3a3a", fg="white")
        
        self.rb_buy.pack(side=tk.LEFT, expand=True, padx=5)
        self.rb_sell.pack(side=tk.LEFT, expand=True, padx=5)
        self.rb_risk.pack(side=tk.LEFT, expand=True, padx=5)
        
        # Save Button
        save_btn = tk.Button(
            control_frame, text="Save & Next [0]", command=self.save_and_advance, 
            font=("Arial", 12, "bold"), bg="#0056b3", fg="white", activebackground="#004085", width=15
        )
        save_btn.pack(side=tk.RIGHT, padx=20)

    def bind_keyboard_shortcuts(self):
        self.root.bind("1", lambda event: self.set_label_via_hotkey("BUY"))
        self.root.bind("2", lambda event: self.set_label_via_hotkey("SELL"))
        self.root.bind("3", lambda event: self.set_label_via_hotkey("RISK"))
        self.root.bind("0", lambda event: self.save_and_advance())
        self.root.bind("+", lambda event: self.zoom_in())
        self.root.bind("=", lambda event: self.zoom_in()) 
        self.root.bind("-", lambda event: self.zoom_out())
        self.root.bind("*", lambda event: self.zoom_reset())
        self.root.bind("<Delete>", lambda event: self.delete_current_image())

    def set_label_via_hotkey(self, value):
        if self.image_list:
            self.selected_label.set(value)
            self.update_border_color()

    def update_border_color(self):
        status = self.selected_label.get()
        if status == "BUY":
            self.border_frame.config(bg="#28a745") 
        elif status == "SELL":
            self.border_frame.config(bg="#dc3545") 
        elif status == "RISK":
            self.border_frame.config(bg="#007bff") 
        else:
            self.border_frame.config(bg="#3a3a3a") 

    def zoom_in(self):
        self.zoom_scale += 0.25  
        self.display_current_state()

    def zoom_out(self):
        if self.zoom_scale > 0.25:
            self.zoom_scale -= 0.25
            self.display_current_state()

    def zoom_reset(self):
        self.zoom_scale = 1.0
        self.display_current_state()

    def load_folder(self):
        selected_dir = filedialog.askdirectory()
        if not selected_dir:
            return
            
        self.image_folder = selected_dir
        self.csv_path = os.path.join(self.image_folder, "annotations.csv")
        self.annotations_dict.clear()
        
        if os.path.exists(self.csv_path):
            with open(self.csv_path, mode='r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader, None) 
                for row in reader:
                    if len(row) >= 2:
                        self.annotations_dict[row[0]] = row[1]

        self.refresh_image_list()

        if not self.image_list:
            messagebox.showwarning("Empty Workspace", "No images found in this folder.")
            return
            
        # Automatic Session Resume Setup
        self.current_index = len(self.image_list) 
        for i, filename in enumerate(self.image_list):
            if filename not in self.annotations_dict:
                self.current_index = i
                break
                
        self.display_current_state()

    def refresh_image_list(self):
        if not self.image_folder:
            return
        self.image_list = [f for f in os.listdir(self.image_folder) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        self.image_list.sort()

    def display_current_state(self):
        if 0 <= self.current_index < len(self.image_list):
            img_name = self.image_list[self.current_index]
            img_path = os.path.join(self.image_folder, img_name)
            
            img = Image.open(img_path)
            
            # 1. Calculate new targeted scale dimensions
            target_w = int(self.base_width * self.zoom_scale)
            target_h = int(self.base_height * self.zoom_scale)
            
            resized_img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
            self.photo = ImageTk.PhotoImage(resized_img)
            
            # 2. Render image structural data
            self.canvas.itemconfig(self.img_container, image=self.photo)
            
            # 3. Configure the scrollable region boundaries first
            self.canvas.config(scrollregion=(0, 0, target_w, target_h))
            
            # Force Tkinter to refresh geometry updates completely before calculating dimensions
            self.root.update_idletasks()
            self.canvas.update()
            
            # 4. Grab active pixel measurements of the workspace canvas window wrapper
            canvas_w = self.canvas.winfo_width()
            canvas_h = self.canvas.winfo_height()
            
            # Fallbacks to default sizing boundaries if drawing process handles are latent
            if canvas_w <= 1: canvas_w = 840
            if canvas_h <= 1: canvas_h = 440
            
            # 5. Position the item exactly at the center of the total canvas scroll bounds
            center_x = target_w / 2
            center_y = target_h / 2
            self.canvas.coords(self.img_container, center_x, center_y)
            
            # 6. Center the scroll view on the focal point automatically
            if target_w > canvas_w:
                x_view = (center_x - (canvas_w / 2)) / target_w
                self.canvas.xview_moveto(x_view)
            else:
                self.canvas.xview_moveto(0)
                
            if target_h > canvas_h:
                y_view = (center_y - (canvas_h / 2)) / target_h
                self.canvas.yview_moveto(y_view)
            else:
                self.canvas.yview_moveto(0)
            
            # Update navigation and status bars
            self.prev_btn.config(state=tk.NORMAL if self.current_index > 0 else tk.DISABLED)
            self.next_btn.config(state=tk.NORMAL if self.current_index < len(self.image_list) - 1 else tk.DISABLED)
            
            if img_name in self.annotations_dict:
                self.selected_label.set(self.annotations_dict[img_name])
            else:
                self.selected_label.set("None")
                
            self.update_border_color()
            self.status_label.config(text=f"Index: {self.current_index + 1}/{len(self.image_list)}  |  Zoom: {int(self.zoom_scale*100)}%  |  File: {img_name}")
        else:
            self.canvas.itemconfig(self.img_container, image="")
            self.selected_label.set("None")
            self.update_border_color()
            if len(self.image_list) == 0:
                self.status_label.config(text="No images left inside folder.")
            else:
                messagebox.showinfo("Finished", "End of dataset index reached.")

    def save_and_advance(self):
        if not self.image_list:
            return
            
        label = self.selected_label.get()
        if label == "None":
            return 
            
        img_name = self.image_list[self.current_index]
        self.annotations_dict[img_name] = label 
        
        self.write_all_to_csv()
        
        if self.current_index < len(self.image_list) - 1:
            self.current_index += 1
            self.display_current_state()
        else:
            messagebox.showinfo("End", "All files accounted for! CSV records updated successfully.")

    def delete_current_image(self):
        if not self.image_list or self.current_index >= len(self.image_list):
            return
            
        img_name = self.image_list[self.current_index]
        img_path = os.path.join(self.image_folder, img_name)
        
        if messagebox.askyesno("Delete File?", f"Are you sure you want to permanently delete:\n{img_name}?"):
            try:
                if img_name in self.annotations_dict:
                    del self.annotations_dict[img_name]
                if os.path.exists(img_path):
                    os.remove(img_path)
                
                self.write_all_to_csv()
                self.refresh_image_list()
                
                if self.current_index >= len(self.image_list):
                    self.current_index = max(0, len(self.image_list) - 1)
                    
                self.display_current_state()
            except Exception as e:
                messagebox.showerror("System Failure", f"Unable to delete file:\n{e}")

    def go_previous(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.display_current_state()

    def go_next(self):
        if self.current_index < len(self.image_list) - 1:
            self.current_index += 1
            self.display_current_state()

    def write_all_to_csv(self):
        try:
            with open(self.csv_path, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["Image Name", "Label"])
                for name in sorted(self.annotations_dict.keys()):
                    if os.path.exists(os.path.join(self.image_folder, name)):
                        writer.writerow([name, self.annotations_dict[name]])
        except Exception as e:
            messagebox.showerror("Storage Error", f"Unable to commit changes to CSV:\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = FastCSVAnnotator(root)
    root.mainloop()