#!/usr/bin/env python3
"""
JSON行日志聚合统计工具
支持按指定字段分组，使用count/sum/avg聚合函数
流式处理，边读边聚合，内存占用低
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional


class GroupAggregator:
    """
    分组聚合状态管理器
    用于边读边聚合，只存储聚合状态，不存储原始数据
    """
    
    def __init__(self, agg_func: str, value_field: Optional[str] = None):
        """
        初始化分组聚合器
        
        Args:
            agg_func: 聚合函数类型 (count/sum/avg)
            value_field: 值字段名 (sum/avg时需要)
        """
        self.agg_func = agg_func
        self.value_field = value_field
        
        # 根据聚合函数类型选择不同的数据结构
        if agg_func == 'count':
            # count: 只需要计数
            self._counts: Dict[Any, int] = defaultdict(int)
        elif agg_func == 'sum':
            # sum: 需要总和
            self._sums: Dict[Any, float] = defaultdict(float)
        elif agg_func == 'avg':
            # avg: 需要总和和计数
            self._sums: Dict[Any, float] = defaultdict(float)
            self._counts: Dict[Any, int] = defaultdict(int)
        else:
            raise ValueError(f"不支持的聚合函数: {agg_func}")
    
    def process_item(self, group_value: Any, item: Dict[str, Any]) -> None:
        """
        处理单个数据项，更新聚合状态
        
        Args:
            group_value: 分组值
            item: 原始数据项
        """
        if self.agg_func == 'count':
            self._counts[group_value] += 1
        
        elif self.agg_func == 'sum':
            value = item.get(self.value_field, 0)
            if isinstance(value, (int, float)):
                self._sums[group_value] += value
            else:
                # 非数字值忽略，或者可以选择警告
                pass
        
        elif self.agg_func == 'avg':
            value = item.get(self.value_field)
            if isinstance(value, (int, float)):
                self._sums[group_value] += value
                self._counts[group_value] += 1
    
    def get_results(self) -> Dict[Any, Any]:
        """
        获取最终聚合结果
        
        Returns:
            聚合结果字典，键为分组值，值为聚合结果
        """
        results = {}
        
        if self.agg_func == 'count':
            for group_value, count in self._counts.items():
                results[group_value] = count
        
        elif self.agg_func == 'sum':
            for group_value, total in self._sums.items():
                results[group_value] = total
        
        elif self.agg_func == 'avg':
            # 获取所有出现过的分组值（sums和counts的并集）
            all_groups = set(self._sums.keys()) | set(self._counts.keys())
            for group_value in all_groups:
                count = self._counts.get(group_value, 0)
                if count > 0:
                    results[group_value] = self._sums.get(group_value, 0) / count
                else:
                    results[group_value] = 0.0
        
        return results
    
    def get_total_count(self) -> int:
        """
        获取总处理数（仅count聚合时有效）
        
        Returns:
            总记录数
        """
        if self.agg_func == 'count':
            return sum(self._counts.values())
        elif self.agg_func == 'avg':
            return sum(self._counts.values())
        return 0


class JSONAggregator:
    """JSON行聚合统计器"""
    
    # 缺失分组字段的处理策略
    MISSING_FIELD_IGNORE = 'ignore'      # 忽略该行
    MISSING_FIELD_GROUP = 'group'         # 归入单独分组
    MISSING_FIELD_NULL = 'null'           # 作为null分组（旧行为）
    
    def __init__(self):
        pass
    
    def aggregate(self, 
                  input_path: str, 
                  group_field: str, 
                  agg_func: str, 
                  value_field: Optional[str] = None,
                  recursive: bool = True,
                  missing_field_strategy: str = MISSING_FIELD_IGNORE,
                  missing_group_name: str = '__MISSING__') -> Dict[Any, Any]:
        """
        聚合JSON行数据（流式处理，边读边聚合）
        
        Args:
            input_path: 输入文件或目录路径
            group_field: 分组字段名
            agg_func: 聚合函数 (count/sum/avg)
            value_field: 值字段名 (sum/avg时需要)
            recursive: 是否递归处理子目录 (默认: True)
            missing_field_strategy: 缺失分组字段的处理策略
                - 'ignore': 忽略该行
                - 'group': 归入单独分组
                - 'null': 作为null分组（旧行为）
            missing_group_name: 单独分组的名称 (默认: '__MISSING__')
        
        Returns:
            聚合结果字典，键为分组值，值为聚合结果
        """
        # 验证参数
        valid_agg_funcs = ['count', 'sum', 'avg']
        if agg_func not in valid_agg_funcs:
            raise ValueError(f"不支持的聚合函数: {agg_func}，支持: {valid_agg_funcs}")
        
        if agg_func in ['sum', 'avg'] and not value_field:
            raise ValueError(f"聚合函数 {agg_func} 需要指定值字段 (--value-field)")
        
        valid_strategies = [self.MISSING_FIELD_IGNORE, self.MISSING_FIELD_GROUP, self.MISSING_FIELD_NULL]
        if missing_field_strategy not in valid_strategies:
            raise ValueError(f"不支持的缺失字段处理策略: {missing_field_strategy}，支持: {valid_strategies}")
        
        # 创建分组聚合器（流式处理）
        group_agg = GroupAggregator(agg_func, value_field)
        
        # 统计信息
        total_lines = 0
        skipped_lines = 0
        missing_field_lines = 0
        invalid_json_lines = 0
        
        # 获取要处理的文件列表
        files_to_process = self._get_files_to_process(input_path, recursive)
        
        if not files_to_process:
            sys.stderr.write(f"警告: 没有找到要处理的文件\n")
            return {}
        
        sys.stderr.write(f"信息: 找到 {len(files_to_process)} 个文件待处理\n")
        
        for file_path in files_to_process:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    for line_number, line in enumerate(f, 1):
                        total_lines += 1
                        line = line.strip()
                        
                        if not line:
                            skipped_lines += 1
                            continue
                        
                        # 解析JSON
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError as e:
                            invalid_json_lines += 1
                            sys.stderr.write(f"警告: 跳过无效的JSON行 {file_path}:{line_number}: {e}\n")
                            continue
                        
                        # 处理分组字段
                        if group_field not in data:
                            missing_field_lines += 1
                            
                            if missing_field_strategy == self.MISSING_FIELD_IGNORE:
                                # 忽略该行
                                continue
                            elif missing_field_strategy == self.MISSING_FIELD_GROUP:
                                # 归入单独分组
                                group_value = missing_group_name
                            else:  # MISSING_FIELD_NULL
                                # 作为null分组（旧行为）
                                group_value = None
                        else:
                            group_value = data[group_field]
                        
                        # 流式聚合：处理当前数据项
                        group_agg.process_item(group_value, data)
                        
            except Exception as e:
                sys.stderr.write(f"错误: 无法读取文件 {file_path}: {e}\n")
                continue
        
        # 输出统计信息
        sys.stderr.write(f"\n处理统计:\n")
        sys.stderr.write(f"  总行数: {total_lines}\n")
        sys.stderr.write(f"  空行跳过: {skipped_lines}\n")
        sys.stderr.write(f"  无效JSON: {invalid_json_lines}\n")
        sys.stderr.write(f"  缺失分组字段: {missing_field_lines}\n")
        
        # 获取最终结果
        results = group_agg.get_results()
        
        return results
    
    def _get_files_to_process(self, input_path: str, recursive: bool = True) -> List[str]:
        """
        获取要处理的文件列表
        
        Args:
            input_path: 输入路径
            recursive: 是否递归处理子目录
        
        Returns:
            文件路径列表
        """
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"路径不存在: {input_path}")
        
        if os.path.isfile(input_path):
            return [input_path]
        elif os.path.isdir(input_path):
            files = []
            if recursive:
                # 递归遍历所有子目录
                for root, dirs, filenames in os.walk(input_path):
                    for filename in filenames:
                        if self._is_supported_file(filename):
                            files.append(os.path.join(root, filename))
            else:
                # 只处理当前目录
                for filename in os.listdir(input_path):
                    full_path = os.path.join(input_path, filename)
                    if os.path.isfile(full_path) and self._is_supported_file(filename):
                        files.append(full_path)
            
            return files
        else:
            raise ValueError(f"无效的路径类型: {input_path}")
    
    def _is_supported_file(self, filename: str) -> bool:
        """
        检查文件是否是支持的类型
        
        Args:
            filename: 文件名
        
        Returns:
            是否支持
        """
        supported_extensions = ['.json', '.log', '.txt', '.jsonl']
        return any(filename.endswith(ext) for ext in supported_extensions)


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
        group_values = [str(k) if k is not None else 'null' for k in results.keys()]
        agg_values = [str(v) if isinstance(v, int) else f"{v:.2f}" if isinstance(v, float) else str(v) for v in results.values()]
        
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
            group_str = str(group_value) if group_value is not None else 'null'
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
        # 转换键为字符串（因为JSON键必须是字符串）
        serializable_results = {}
        for key, value in results.items():
            if key is None:
                serializable_results['null'] = value
            else:
                serializable_results[str(key)] = value
        
        output = {
            'group_field': group_field,
            'aggregation': agg_func,
            'results': serializable_results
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
            group_str = str(group_value) if group_value is not None else 'null'
            # 处理CSV特殊字符
            if ',' in group_str or '"' in group_str:
                group_str = f'"{group_str.replace("\"", "\"\"")}"'
            lines.append(f"{group_str},{agg_value}")
        
        return '\n'.join(lines)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='JSON行日志聚合统计工具（流式处理，内存占用低）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  # 按status字段统计各状态的请求数
  python json_aggregator.py -i logs.json -g status -a count
  
  # 按status字段统计response_time的总和
  python json_aggregator.py -i logs.json -g status -a sum -v response_time_ms
  
  # 按status字段统计response_time的平均值，输出JSON格式
  python json_aggregator.py -i logs.json -g status -a avg -v response_time_ms -f json
  
  # 只处理当前目录，不递归子目录
  python json_aggregator.py -i ./logs -g status -a count --no-recursive
  
  # 缺失分组字段的行归入单独分组
  python json_aggregator.py -i logs.json -g status -a count --missing-field group
  
  # 缺失分组字段的行忽略
  python json_aggregator.py -i logs.json -g status -a count --missing-field ignore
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
    
    # 新增选项
    parser.add_argument('--no-recursive', action='store_true',
                        help='不递归处理子目录，只处理当前目录')
    parser.add_argument('--missing-field', default='ignore', choices=['ignore', 'group', 'null'],
                        help='缺失分组字段的处理策略: ignore(忽略), group(归入单独分组), null(作为null分组) (默认: ignore)')
    parser.add_argument('--missing-group-name', default='__MISSING__',
                        help='单独分组的名称 (默认: __MISSING__)')
    
    args = parser.parse_args()
    
    try:
        # 执行聚合
        aggregator = JSONAggregator()
        
        # 确定递归策略
        recursive = not args.no_recursive
        
        # 确定缺失字段处理策略
        missing_field_strategy = args.missing_field
        
        results = aggregator.aggregate(
            input_path=args.input,
            group_field=args.group_field,
            agg_func=args.aggregation,
            value_field=args.value_field,
            recursive=recursive,
            missing_field_strategy=missing_field_strategy,
            missing_group_name=args.missing_group_name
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
