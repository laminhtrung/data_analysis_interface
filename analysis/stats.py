import os
from collections import defaultdict
from pathlib import Path

def load_dataset_info(dataset_root):
    import glob, yaml
    yaml_file = glob.glob(os.path.join(dataset_root, "*.yaml"))
    if not yaml_file:
        raise FileNotFoundError("YAML file not found in dataset root.")
    with open(yaml_file[0], 'r') as f:
        data_cfg = yaml.safe_load(f)
    class_names = {i: name for i, name in enumerate(data_cfg['names'])}
    return class_names

def analyze_split(dataset_root: Path, split: str):
    total_objects = 0
    total_images = 0
    objects_per_class = defaultdict(int)
    splits_to_process = []

    if split == "all":
        # Tính tổng trên tất cả các split train, val, test
        splits_to_process = ["train", "val", "test"]
    else:
        splits_to_process = [split]

    for sp in splits_to_process:
        image_dir = dataset_root / sp / "images"
        label_dir = dataset_root / sp / "labels"

        if not os.path.exists(image_dir) or not os.path.exists(label_dir):
            print(f"Warning: Folder {image_dir} or {label_dir} does not exist, skipping split '{sp}'")
            continue

        image_files = [f for f in os.listdir(image_dir) if f.endswith(('.jpg', '.png'))]
        total_images += len(image_files)

        label_files = [f for f in os.listdir(label_dir) if f.endswith('.txt')]

        total_labels = len(label_files)

        for label_f in label_files:
            label_path = os.path.join(label_dir, label_f)
            with open(label_path, 'r') as f:
                lines = f.readlines()
                for line in lines:
                    parts = line.strip().split()
                    if len(parts) >= 5:
                        try:
                            cls_id = int(parts[0])
                            objects_per_class[cls_id] += 1
                            total_objects += 1
                        except ValueError:
                            # Nếu không parse được class id, bỏ qua dòng đó
                            pass

    avg_objects_per_image = round(total_objects / total_images, 2) if total_images > 0 else 0

    return {
        'total_images': total_images,
        'total_labels': total_objects,  # tổng số object (label) chứ không phải file label
        'total_objects': total_objects,
        'avg_objects_per_image': avg_objects_per_image,
        'objects_per_class': dict(objects_per_class),
    }
