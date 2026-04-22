import re
import json
import os
from typing import List, Dict, Tuple


class ImageExtractor:
    def __init__(self, md_file_path: str):
        self.md_file_path = md_file_path
        self.md_dir = os.path.dirname(md_file_path)
        self.md_lines = None
        self.images = []
        self.titles = []

    def load_markdown(self):
        with open(self.md_file_path, 'r', encoding='utf-8') as f:
            self.md_lines = f.readlines()
        return len(self.md_lines)

    def extract_all_titles(self):
        """提取所有标题及其行号"""
        for line_num, line in enumerate(self.md_lines, 1):
            line_stripped = line.strip()
            if line_stripped.startswith('#'):
                level = len(line_stripped) - len(line_stripped.lstrip('#'))
                title = line_stripped.lstrip('#').strip()
                self.titles.append({
                    'line_number': line_num,
                    'level': level,
                    'title': title,
                    'full_line': line_stripped
                })
        return self.titles

    def extract_all_images(self) -> List[Dict]:
        """提取所有图片"""
        img_pattern = r'!\[.*?\]\((images/.*?)\)'
        
        for line_num, line in enumerate(self.md_lines, 1):
            matches = re.findall(img_pattern, line)
            for match in matches:
                img_rel_path = match
                img_filename = img_rel_path.split('/')[-1]
                img_anchor_id = img_filename
                
                self.images.append({
                    'index': len(self.images),
                    'line_number': line_num,
                    'img_anchor_id': img_anchor_id,
                    'img_path': img_rel_path,
                    'img_full_path': os.path.join(self.md_dir, img_rel_path),
                    'postfix': img_filename.split('.')[-1] if '.' in img_filename else 'jpg'
                })
        
        return self.images

    def find_surrounding_titles(self, line_number: int) -> Tuple[Dict, Dict]:
        """
        找到图片前后的标题
        向前找最近的标题（包含当前行之前的）
        向后找最近的标题（包含当前行之后的）
        """
        prev_title = None
        next_title = None
        
        for title in self.titles:
            if title['line_number'] < line_number:
                prev_title = title
            elif title['line_number'] >= line_number:
                next_title = title
                break
        
        return prev_title, next_title

    def extract_context(self, line_number: int) -> Dict:
        """
        提取图片上下文
        策略：
        1. 找到图片前后的标题，确定section范围
        2. 如果section长度 <= 1000字，返回完整section
        3. 如果section长度 > 1000字，截取图片前后各250字
        """
        prev_title, next_title = self.find_surrounding_titles(line_number)
        
        # 确定section的起始和结束行（基于标题）
        start_line = 1
        end_line = len(self.md_lines)
        
        if prev_title:
            start_line = prev_title['line_number']
            
            # 找到同级或更高级标题作为结束边界
            if next_title:
                # 如果下一个标题的级别 <= 当前标题级别，则作为结束边界
                if next_title['level'] <= prev_title['level']:
                    end_line = next_title['line_number'] - 1
                else:
                    # 否则继续找同级或更高级标题
                    for i, title in enumerate(self.titles):
                        if title['line_number'] > prev_title['line_number']:
                            if title['level'] <= prev_title['level']:
                                end_line = title['line_number'] - 1
                                break
                    else:
                        # 没找到，就用所有标题中最小行号大于当前标题的
                        for title in self.titles:
                            if title['line_number'] > prev_title['line_number']:
                                end_line = title['line_number'] - 1
                                break
        
        # 提取section内容
        section_lines = self.md_lines[start_line - 1:end_line]
        section_text = ''.join(section_lines)
        
        # 判断是否需要截断
        section_char_count = len(section_text)
        context_text = section_text
        is_truncated = False
        
        if section_char_count > 1000:
            # 截取图片前后各250字
            # 找到图片所在行的相对位置
            img_line_relative_pos = line_number - start_line
            
            # 计算前后字符数
            text_before = ''.join(section_lines[:img_line_relative_pos])
            text_after = ''.join(section_lines[img_line_relative_pos + 1:])
            
            # 截取前后各250字
            before_context = text_before[-250:] if len(text_before) > 250 else text_before
            after_context = text_after[:250] if len(text_after) > 250 else text_after
            
            context_text = before_context + after_context
            is_truncated = True
        
        return {
            'context': context_text,
            'context_length': len(context_text),
            'section_length': section_char_count,
            'is_truncated': is_truncated,
            'prev_title': prev_title['title'] if prev_title else None,
            'next_title': next_title['title'] if next_title else None,
            'start_line': start_line,
            'end_line': end_line
        }

    def extract_images_for_test(self, skip_first: int = 10, skip_last: int = 10, target_count: int = 50) -> List[Dict]:
        """
        提取用于测试的图片
        """
        self.load_markdown()
        self.extract_all_titles()
        all_images = self.extract_all_images()
        
        valid_images = all_images[skip_first:-skip_last] if skip_last > 0 else all_images[skip_first:]
        
        if len(valid_images) < target_count:
            raise ValueError(f"Valid images ({len(valid_images)}) less than target ({target_count})")
        
        step = len(valid_images) // target_count
        selected_indices = [i * step for i in range(target_count)]
        
        selected_images = []
        for idx in selected_indices:
            img = valid_images[idx]
            
            # 提取上下文
            context_info = self.extract_context(img['line_number'])
            
            img.update({
                'section_title': context_info['prev_title'],
                'context': context_info['context'],
                'context_length': context_info['context_length'],
                'section_length': context_info['section_length'],
                'is_truncated': context_info['is_truncated'],
                'context_start_line': context_info['start_line'],
                'context_end_line': context_info['end_line']
            })
            
            selected_images.append(img)
        
        return selected_images


def main():
    md_file_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md"
    output_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/extracted_images.json"
    
    extractor = ImageExtractor(md_file_path)
    selected_images = extractor.extract_images_for_test(skip_first=10, skip_last=10, target_count=50)
    
    # 统计信息
    stats = {
        'total_images': len(extractor.images),
        'total_titles': len(extractor.titles),
        'selected_count': len(selected_images),
        'avg_context_length': sum(img['context_length'] for img in selected_images) / len(selected_images),
        'max_context_length': max(img['context_length'] for img in selected_images),
        'min_context_length': min(img['context_length'] for img in selected_images),
        'avg_section_length': sum(img['section_length'] for img in selected_images) / len(selected_images),
        'truncated_count': sum(1 for img in selected_images if img['is_truncated'])
    }
    
    output_data = {
        'stats': stats,
        'images': selected_images
    }
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    
    print(f"Extracted {len(selected_images)} images to {output_path}")
    print(f"Context stats: avg={stats['avg_context_length']:.0f}, max={stats['max_context_length']}, min={stats['min_context_length']}")
    print(f"Section stats: avg={stats['avg_section_length']:.0f}")
    print(f"Truncated count: {stats['truncated_count']}/{len(selected_images)}")
    
    # 打印前3个图片的详细信息用于审核
    print("\n" + "=" * 80)
    print("First 3 images for review:")
    print("=" * 80)
    for i, img in enumerate(selected_images[:3], 1):
        print(f"\nImage {i}:")
        print(f"  File: {img['img_anchor_id'][:60]}...")
        print(f"  Line: {img['line_number']}")
        print(f"  Section: {img['section_title']}")
        print(f"  Context range: {img['context_start_line']}-{img['context_end_line']}")
        print(f"  Section length: {img['section_length']} chars")
        print(f"  Context length: {img['context_length']} chars")
        print(f"  Truncated: {img['is_truncated']}")
        print(f"  Context preview: {img['context'][:200]}...")


if __name__ == "__main__":
    main()
