from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class ImageSave:
    """图片保存数据类
    
    Attributes:
        img_anchor_id: 图片唯一标识
        img_path: 图片相对路径
        section_title: 所属章节标题
        summary: 图片概述
        detail_desc: 详细描述
        context: 图片上下文
        img_type: 图片类型 (table/chart/photo/diagram/flowchart)
        postfix: 文件扩展名
        line_number: 在 Markdown 中的行号
        summary_vec: Summary 的 embedding 向量
        detail_vec: Detail 的 embedding 向量
    """
    img_anchor_id: str
    img_path: str
    section_title: str
    summary: str
    detail_desc: str
    context: str
    img_type: str
    postfix: str
    line_number: int = 0
    summary_vec: Optional[List[float]] = None
    detail_vec: Optional[List[float]] = None
