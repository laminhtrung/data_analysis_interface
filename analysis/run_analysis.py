from pathlib import Path
import os
import glob
import yaml
import json
from analysis.stats import analyze_split
from analysis.visualize import (
    bar_chart_objects_per_class,
    pie_chart_class_distribution,
    visualize_split_distribution,
)

def analyze_dataset(dataset_dir: str, output_file: str):
    dataset_root = Path(dataset_dir)
    yaml_file = glob.glob(str(dataset_root / "*.yaml"))

    if not yaml_file:
        raise FileNotFoundError("YAML file does not exist!")

    yaml_path = yaml_file[0]
    with open(yaml_path, 'r') as f:
        data_cfg = yaml.safe_load(f)

    class_names = {i: name for i, name in enumerate(data_cfg['names'])}

    output_file_path = Path(output_file)
    output_dir = output_file_path.parent
    os.makedirs(output_dir, exist_ok=True)

    split_image_stats = {}
    all_stats = {}

    # Bạn có thể muốn phân tích từng split riêng biệt hoặc chỉ "all"
    splits = ["train", "val", "test", "all"]  # Thêm các split riêng biệt nếu muốn

    for split in splits:
        print(f"Analyzing split: {split}")
        stats = analyze_split(dataset_root, split)

        # Nếu split không có ảnh (vd skip vì không tồn tại folder), bỏ qua
        if stats.get("total_images", 0) == 0:
            print(f"Skip split '{split}' vì không có ảnh hoặc thư mục không tồn tại.")
            continue

        bar_chart_objects_per_class(split, stats, class_names, output_dir)
        pie_chart_class_distribution(split, stats, class_names, output_dir)

        split_image_stats[split] = stats["total_images"]
        all_stats[split] = stats

    visualize_split_distribution(split_image_stats, output_dir)

    with open(output_file_path, "w") as f:
        json.dump(all_stats, f, indent=2)

    return all_stats
