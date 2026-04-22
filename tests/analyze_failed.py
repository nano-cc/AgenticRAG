import json

# 读取结果文件
with open(
    "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json", "r"
) as f:
    direct_results = json.load(f)

with open(
    "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json", "r"
) as f:
    context_results = json.load(f)

# 找出失败的图片
direct_failed = [img for img in direct_results if not img["vlm_result"]["success"]]
context_failed = [img for img in context_results if not img["vlm_result"]["success"]]

print("=" * 80)
print("VLM Processing Summary")
print("=" * 80)
print(f"\nDIRECT mode:")
print(f"  Total: {len(direct_results)}")
print(f"  Success: {len(direct_results) - len(direct_failed)}")
print(f"  Failed: {len(direct_failed)}")

if direct_failed:
    print(f"\n  Failed images:")
    for i, img in enumerate(direct_failed, 1):
        print(
            f"    {i}. {img['img_anchor_id'][:60]}... (Error: {img['vlm_result'].get('error', 'Unknown')[:50]})"
        )

print(f"\nCONTEXT mode:")
print(f"  Total: {len(context_results)}")
print(f"  Success: {len(context_results) - len(context_failed)}")
print(f"  Failed: {len(context_failed)}")

if context_failed:
    print(f"\n  Failed images:")
    for i, img in enumerate(context_failed, 1):
        print(
            f"    {i}. {img['img_anchor_id'][:60]}... (Error: {img['vlm_result'].get('error', 'Unknown')[:50]})"
        )

# 保存失败的图片信息
failed_data = {
    "direct_failed": [
        {
            "index": img["index"],
            "img_anchor_id": img["img_anchor_id"],
            "img_path": img["img_path"],
            "img_full_path": img["img_full_path"],
            "postfix": img["postfix"],
            "section_title": img["section_title"],
            "context": img["context"],
            "error": img["vlm_result"].get("error", "Unknown"),
        }
        for img in direct_failed
    ],
    "context_failed": [
        {
            "index": img["index"],
            "img_anchor_id": img["img_anchor_id"],
            "img_path": img["img_path"],
            "img_full_path": img["img_full_path"],
            "postfix": img["postfix"],
            "section_title": img["section_title"],
            "context": img["context"],
            "error": img["vlm_result"].get("error", "Unknown"),
        }
        for img in context_failed
    ],
}

with open(
    "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/failed_images.json",
    "w",
    encoding="utf-8",
) as f:
    json.dump(failed_data, f, ensure_ascii=False, indent=2)

print(
    f"\nFailed images saved to: /mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/failed_images.json"
)
