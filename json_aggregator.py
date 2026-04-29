#!/usr/bin/env python3
"""
JSON行日志聚合统计工具
支持按指定字段分组，使用count/sum/avg聚合函数
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional


class JSONAggregator:
    """JSON行聚合统计器"""
    
    def __init__(self):
        self.aggregators = {
            'count': self._aggregate_count,
            'sum': self._aggregate_sum,
            'avg': self._aggregate_avg
        }
    
    def _aggregate_count(self, group: List[Dict[str, Any]], value_field: Optional[str] = None) -> int:
        """计数聚合"""
        return len(group)
    
    def _aggregate_sum(self, group: List[Dict[str, Any]], value_field: str) -> float:
        """求和聚合"""
        total = 0.0
        for item in group:
            value = item.get(value_field, 0)
            if isinstance(value, (int, float)):
                total += value
        return total
    
    def _aggregate_avg(self, group: List[Dict[str, Any]], value_field: str) -> float:
        """平均值聚合"""
        if not group:
            return 0.0
        
        total = 0.0
        count = 0
        for item in group:
            value = item.get(value_field)
            if isinstance(value, (int, float)):
                total += value
                count += 1
        
        return total / count if count > 0 else 0.0
    
    def aggregate(self, 
                  input_path: str, 
                  group_field: str, 
                  agg_func: str, 
                  value_field: Optional[str] = None) -> Dict[Any, Any]:
        """
        聚合JSON行数据
        
        Args:
            input_path: 输入文件或目录路径
            group_field: 分组字段名
            agg_func: 聚合函数 (count/sum/avg)
            value_field: 值字段名 (sum/avg时需要)
        
        Returns:
            聚合结果字典，键为分组值，值为聚合结果
        """
        if agg_func not in self.aggregators:
            raise ValueError(f"不支持的聚合函数: {agg_func}")
        
        if agg_func in ['sum', 'avg'] and not value_field:
            raise ValueError(f"聚合函数 {agg_func} 需要指定值字段 (--value-field)")
        
        # 按分组字段收集数据
        groups = defaultdict(list)
        
        # 处理输入路径
        files_to_process = self._get_files_to_process(input_path)
        
        for file_path in files_to_process:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    for line_number, line in enumerate(f, 1):
                        line = line.strip()
                        if not line:
                            continue
                        
                        try:
                            data = json.loads(line)
                            group_value = data.get(group_field)
                            groups[group_value].append(data)
                        except json.JSONDecodeError as e:
                            sys.stderr.write(f"警告: 跳过无效的JSON行 {file_path}:{line_number}: {e}\n")
                            continue
            except Exception as e:
                sys.stderr.write(f"错误: 无法读取文件 {file_path}: {e}\n")
                continue
        
        # 执行聚合
        results = {}
        for group_value, items in groups.items():
            results[group_value] = self.aggregators[agg_func](items, value_field)
        
        return results
    
    def _get_files_to_process(self, input_path: str) -> List[str]:
        """获取要处理的文件列表"""
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"路径不存在: {input_path}")
        
        if os.path.isfile(input_path):
            return [input_path]
        elif os.path.isdir(input_path):
            files = []
            for root, dirs, filenames in os.walk(input_path):
                for filename in filenames:
                    if filename.endswith('.json') or filename.endswith('.log') or filename.endswith('.txt'):
                        files.append(os.path.join(root, filename))
            return files
        else:
            raise ValueError(f"无效的路径类型: {input_path}")


class OutputFormatter:
    """输出格式化器"""
    
    def __init__(self):
        self.formatters = {
            'table': self._format_table,
            'json': self._format_json,
            'csv': self._format_csv
        }
    
    def format(self, results: Dict[Any, Any], group_field: str, agg_func: str, 
               value_field: Optional[str] = None, output_format: str = 'table') -> str:
        """
        格式化聚合结果
        
        Args:
            results: 聚合结果字典
            group_field: 分组字段名
            agg_func: 聚合函数
            value_field: 值字段名
            output_format: 输出格式 (table/json/csv)
        
        Returns:
            格式化后的字符串
        """
        if output_format not in self.formatters:
            raise ValueError(f"不支持的输出格式: {output_format}")
        
        return self.formatters[output_format](results, group_field, agg_func, value_field)
    
    def _format_table(self, results: Dict[Any, Any], group_field: str, 
                      agg_func: str, value_field: Optional[str]) -> str:
        """表格格式输出"""
        if not results:
            return "没有找到匹配的数据"
        
        # 计算列宽
        group_values = [str(k) for k in results.keys()]
        agg_values = [str(v) for v in results.values()]
        
        group_col_width = max(len(group_field), max(len(v) for v in group_values), 10)
        agg_col_width = max(len(self._get_agg_header(agg_func, value_field)), 
                           max(len(v) for v in agg_values), 15)
        
        # 构建表头
        header = f"| {group_field:<{group_col_width}} | {self._get_agg_header(agg_func, value_field):<{agg_col_width}} |"
        separator = f"+{'-' * (group_col_width + 2)}+{'-' * (agg_col_width + 2)}+"
        
        # 构建数据行
        lines = [separator, header, separator]
        
        # 按聚合结果排序
        sorted_results = sorted(results.items(), key=lambda x: x[1], reverse=True)
        
        for group_value, agg_value in sorted_results:
            group_str = str(group_value)
            agg_str = str(agg_value) if isinstance(agg_value, int) else f"{agg_value:.2f}" if isinstance(agg_value, float) else str(agg_value)
            lines.append(f"| {group_str:<{group_col_width}} | {agg_str:<{agg_col_width}} |")
        
        lines.append(separator)
        
        # 添加统计信息
        if agg_func == 'count':
            total = sum(results.values())
            lines.append(f"\n总计: {total} 条记录")
        
        return '\n'.join(lines)
    
    def _get_agg_header(self, agg_func: str, value_field: Optional[str]) -> str:
        """获取聚合列标题"""
        if agg_func == 'count':
            return 'COUNT'
        elif agg_func == 'sum':
            return f"SUM({value_field})"
        elif agg_func == 'avg':
            return f"AVG({value_field})"
        return agg_func.upper()
    
    def _format_json(self, results: Dict[Any, Any], group_field: str, 
                     agg_func: str, value_field: Optional[str]) -> str:
        """JSON格式输出"""
        output = {
            'group_field': group_field,
            'aggregation': agg_func,
            'results': results
        }
        if value_field:
            output['value_field'] = value_field
        return json.dumps(output, ensure_ascii=False, indent=2)
    
    def _format_csv(self, results: Dict[Any, Any], group_field: str, 
                    agg_func: str, value_field: Optional[str]) -> str:
        """CSV格式输出"""
        lines = [f"{group_field},{self._get_agg_header(agg_func, value_field)}"]
        
        # 按聚合结果排序
        sorted_results = sorted(results.items(), key=lambda x: x[1], reverse=True)
        
        for group_value, agg_value in sorted_results:
            group_str = str(group_value)
            # 处理CSV特殊字符
            if ',' in group_str or '"' in group_str:
                group_str = f'"{group_str.replace("\"", "\"\"")}"'
            lines.append(f"{group_str},{agg_value}")
        
        return '\n'.join(lines)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='JSON行日志聚合统计工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  # 按status字段统计各状态的请求数
  python json_aggregator.py -i logs.json -g status -a count
  
  # 按status字段统计response_time的总和
  python json_aggregator.py -i logs.json -g status -a sum -v response_time
  
  # 按status字段统计response_time的平均值，输出JSON格式
  python json_aggregator.py -i logs.json -g status -a avg -v response_time -f json
  
  # 处理整个目录
  python json_aggregator.py -i ./logs -g status -a count
        '''
    )
    
    parser.add_argument('-i', '--input', required=True,
                        help='输入文件或目录路径')
    parser.add_argument('-g', '--group-field', required=True,
                        help='分组字段名')
    parser.add_argument('-a', '--aggregation', required=True, choices=['count', 'sum', 'avg'],
                        help='聚合函数: count(计数), sum(求和), avg(平均值)')
    parser.add_argument('-v', '--value-field',
                        help='值字段名 (sum和avg聚合时需要)')
    parser.add_argument('-f', '--format', default='table', choices=['table', 'json', 'csv'],
                        help='输出格式: table(表格), json(JSON), csv(CSV) (默认: table)')
    
    args = parser.parse_args()
    
    try:
        # 执行聚合
        aggregator = JSONAggregator()
        results = aggregator.aggregate(
            input_path=args.input,
            group_field=args.group_field,
            agg_func=args.aggregation,
            value_field=args.value_field
        )
        
        # 格式化输出
        formatter = OutputFormatter()
        output = formatter.format(
            results=results,
            group_field=args.group_field,
            agg_func=args.aggregation,
            value_field=args.value_field,
            output_format=args.format
        )
        
        print(output)
        
    except Exception as e:
        sys.stderr.write(f"错误: {e}\n")
        sys.exit(1)


if __name__ == '__main__':
    main()
