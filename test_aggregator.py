#!/usr/bin/env python3
"""
测试验证脚本
验证json_aggregator工具的正确性
"""

import json
import subprocess
import sys
import tempfile
import os
import random
import shutil
from datetime import datetime, timedelta


def run_aggregator(input_file: str, group_field: str, agg_func: str, 
                    output_format: str = 'json', value_field: str = None,
                    no_recursive: bool = False, missing_field: str = 'ignore',
                    missing_group_name: str = '__MISSING__') -> dict:
    """
    运行json_aggregator工具
    
    Args:
        input_file: 输入文件路径
        group_field: 分组字段
        agg_func: 聚合函数
        output_format: 输出格式
        value_field: 值字段名
        no_recursive: 不递归处理子目录
        missing_field: 缺失分组字段处理策略
        missing_group_name: 单独分组名称
    
    Returns:
        解析后的JSON结果
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    aggregator_script = os.path.join(script_dir, 'json_aggregator.py')
    
    cmd = [
        sys.executable, aggregator_script,
        '-i', input_file,
        '-g', group_field,
        '-a', agg_func,
        '-f', output_format
    ]
    
    if value_field:
        cmd.extend(['-v', value_field])
    
    if no_recursive:
        cmd.append('--no-recursive')
    
    if missing_field:
        cmd.extend(['--missing-field', missing_field])
    
    if missing_group_name:
        cmd.extend(['--missing-group-name', missing_group_name])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: 工具执行失败")
        print(f"命令: {' '.join(cmd)}")
        print(f"stdout: {result.stdout}")
        print(f"stderr: {result.stderr}")
        sys.exit(1)
    
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        print(f"错误: 无法解析工具输出")
        print(f"stdout: {result.stdout}")
        print(f"stderr: {result.stderr}")
        sys.exit(1)


def generate_large_test_data(num_lines: int, output_file: str, 
                              include_missing_field: bool = False,
                              missing_ratio: float = 0.05) -> dict:
    """
    生成大量测试数据并返回实际统计
    
    Args:
        num_lines: 生成的行数
        output_file: 输出文件路径
        include_missing_field: 是否包含缺失分组字段的行
        missing_ratio: 缺失字段的比例
    
    Returns:
        包含统计信息的字典
    """
    # 常见的HTTP状态码及权重
    statuses = [
        (200, 0.7),    # 成功 - 70%
        (201, 0.05),   # 已创建 - 5%
        (301, 0.03),   # 永久重定向 - 3%
        (302, 0.02),   # 临时重定向 - 2%
        (400, 0.05),   # 错误请求 - 5%
        (404, 0.05),   # 未找到 - 5%
        (500, 0.03),   # 服务器内部错误 - 3%
        (503, 0.02),   # 服务不可用 - 2%
    ]
    
    status_values = [s[0] for s in statuses]
    status_weights = [s[1] for s in statuses]
    
    # 统计信息
    status_counts = {}
    status_response_times = {}  # 用于sum和avg验证
    total_response_time = 0
    lines_without_status = 0
    
    with open(output_file, 'w', encoding='utf-8') as f:
        for _ in range(num_lines):
            # 决定是否缺失status字段
            if include_missing_field and random.random() < missing_ratio:
                lines_without_status += 1
                # 生成没有status字段的行
                paths = ['/api/users', '/api/orders', '/api/products']
                path = random.choice(paths)
                response_time = random.randint(10, 1000)
                now = datetime.now()
                random_seconds = random.randint(0, 24 * 60 * 60)
                timestamp = (now - timedelta(seconds=random_seconds)).isoformat()
                methods = ['GET', 'POST', 'PUT', 'DELETE']
                method = random.choice(methods)
                
                log_entry = {
                    'timestamp': timestamp,
                    'method': method,
                    'path': path,
                    'response_time_ms': response_time
                }
            else:
                # 根据权重选择状态码
                status = random.choices(status_values, weights=status_weights, k=1)[0]
                status_counts[status] = status_counts.get(status, 0) + 1
                
                # 生成其他字段
                paths = ['/api/users', '/api/orders', '/api/products', '/api/login', '/api/logout']
                path = random.choice(paths)
                response_time = random.randint(10, 1000)
                now = datetime.now()
                random_seconds = random.randint(0, 24 * 60 * 60)
                timestamp = (now - timedelta(seconds=random_seconds)).isoformat()
                methods = ['GET', 'POST', 'PUT', 'DELETE']
                method = random.choice(methods)
                
                # 累计响应时间用于验证
                if status not in status_response_times:
                    status_response_times[status] = {'sum': 0, 'count': 0}
                status_response_times[status]['sum'] += response_time
                status_response_times[status]['count'] += 1
                
                log_entry = {
                    'timestamp': timestamp,
                    'status': status,
                    'method': method,
                    'path': path,
                    'response_time_ms': response_time
                }
            
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    
    return {
        'status_counts': status_counts,
        'status_response_times': status_response_times,
        'lines_without_status': lines_without_status,
        'total_lines': num_lines
    }


def test_count_aggregation_large():
    """
    测试count聚合功能（大量数据）
    """
    print("\n" + "=" * 70)
    print("测试: Count聚合功能验证（10万行数据）")
    print("=" * 70)
    
    num_lines = 100000
    
    # 创建临时文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n步骤1: 生成 {num_lines} 行测试数据...")
        stats = generate_large_test_data(num_lines, temp_file_path, include_missing_field=False)
        
        actual_counts = stats['status_counts']
        actual_total = sum(actual_counts.values())
        
        print(f"  实际生成行数: {num_lines}")
        print(f"  有效状态码行数: {actual_total}")
        print(f"  状态码种类: {len(actual_counts)} 种")
        
        print(f"\n步骤2: 运行json_aggregator工具按status字段计数...")
        result = run_aggregator(
            temp_file_path, 
            'status', 
            'count',
            output_format='json',
            missing_field='ignore'
        )
        
        # 获取工具返回的结果
        tool_results = result.get('results', {})
        
        # 将键转换为整数（因为JSON键是字符串）
        tool_counts = {}
        for key, value in tool_results.items():
            try:
                int_key = int(key)
                tool_counts[int_key] = value
            except ValueError:
                tool_counts[key] = value
        
        print(f"\n步骤3: 验证结果正确性...")
        
        # 验证1: 总数是否为10万
        tool_total = sum(tool_counts.values())
        print(f"\n  验证1: 总数验证")
        print(f"    预期总数: {num_lines}")
        print(f"    实际总数: {tool_total}")
        
        if tool_total == num_lines:
            print("    ✓ 通过: 总数正确")
        else:
            print(f"    ✗ 失败: 总数不正确! (预期 {num_lines}, 实际 {tool_total})")
            return False
        
        # 验证2: 各状态码计数是否匹配
        print(f"\n  验证2: 各状态码计数验证")
        all_match = True
        
        # 检查所有实际状态码
        for status, expected_count in actual_counts.items():
            tool_count = tool_counts.get(status, 0)
            if tool_count == expected_count:
                print(f"    状态码 {status}: 预期 {expected_count}, 工具返回 {tool_count} ✓")
            else:
                print(f"    状态码 {status}: 预期 {expected_count}, 工具返回 {tool_count} ✗")
                all_match = False
        
        # 检查工具是否返回了额外的状态码
        for status in tool_counts.keys():
            if status not in actual_counts:
                print(f"    状态码 {status}: 工具返回了意外的状态码 ✗")
                all_match = False
        
        if all_match:
            print(f"\n  ✓ 通过: 所有状态码计数正确")
        else:
            print(f"\n  ✗ 失败: 部分状态码计数不正确")
            return False
        
        print(f"\n" + "=" * 70)
        print("Count测试结果: ✓ 所有验证通过!")
        print("=" * 70)
        
        # 显示详细统计
        print(f"\n详细统计:")
        print("-" * 50)
        sorted_actual = sorted(actual_counts.items(), key=lambda x: x[1], reverse=True)
        for status, count in sorted_actual:
            percentage = (count / num_lines) * 100
            print(f"状态码 {status}: {count} 条 ({percentage:.2f}%)")
        
        return True
        
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def test_sum_aggregation_large():
    """
    测试sum聚合功能（大量数据）
    """
    print("\n" + "=" * 70)
    print("测试: Sum聚合功能验证（10万行数据）")
    print("=" * 70)
    
    num_lines = 100000
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n步骤1: 生成 {num_lines} 行测试数据...")
        stats = generate_large_test_data(num_lines, temp_file_path, include_missing_field=False)
        
        status_response_times = stats['status_response_times']
        actual_total = sum(s['count'] for s in status_response_times.values())
        
        print(f"  实际生成行数: {num_lines}")
        print(f"  有效状态码行数: {actual_total}")
        
        print(f"\n步骤2: 运行json_aggregator工具按status字段统计response_time_ms总和...")
        result = run_aggregator(
            temp_file_path, 
            'status', 
            'sum',
            output_format='json',
            value_field='response_time_ms',
            missing_field='ignore'
        )
        
        tool_results = result.get('results', {})
        
        print(f"\n步骤3: 验证结果正确性...")
        
        # 验证: 各状态码的sum是否正确
        all_match = True
        total_expected_sum = 0
        total_tool_sum = 0
        
        print(f"\n  各状态码Sum验证:")
        for status_str, tool_sum in tool_results.items():
            try:
                status = int(status_str)
            except ValueError:
                status = status_str
            
            if status in status_response_times:
                expected_sum = status_response_times[status]['sum']
                total_expected_sum += expected_sum
                total_tool_sum += tool_sum
                
                # 允许微小的浮点误差
                if abs(tool_sum - expected_sum) < 0.001:
                    print(f"    状态码 {status}: 预期 {expected_sum}, 工具返回 {tool_sum:.0f} ✓")
                else:
                    print(f"    状态码 {status}: 预期 {expected_sum}, 工具返回 {tool_sum:.0f} ✗")
                    all_match = False
        
        # 验证总数
        print(f"\n  总数验证:")
        print(f"    预期总和: {total_expected_sum}")
        print(f"    实际总和: {total_tool_sum:.0f}")
        
        if abs(total_tool_sum - total_expected_sum) < 0.001:
            print("    ✓ 通过: 总和正确")
        else:
            print("    ✗ 失败: 总和不正确!")
            all_match = False
        
        if all_match:
            print(f"\n" + "=" * 70)
            print("Sum测试结果: ✓ 所有验证通过!")
            print("=" * 70)
            return True
        else:
            return False
        
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def test_avg_aggregation_large():
    """
    测试avg聚合功能（大量数据）
    """
    print("\n" + "=" * 70)
    print("测试: Avg聚合功能验证（10万行数据）")
    print("=" * 70)
    
    num_lines = 100000
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n步骤1: 生成 {num_lines} 行测试数据...")
        stats = generate_large_test_data(num_lines, temp_file_path, include_missing_field=False)
        
        status_response_times = stats['status_response_times']
        
        print(f"  实际生成行数: {num_lines}")
        
        print(f"\n步骤2: 运行json_aggregator工具按status字段统计response_time_ms平均值...")
        result = run_aggregator(
            temp_file_path, 
            'status', 
            'avg',
            output_format='json',
            value_field='response_time_ms',
            missing_field='ignore'
        )
        
        tool_results = result.get('results', {})
        
        print(f"\n步骤3: 验证结果正确性...")
        
        # 验证: 各状态码的avg是否正确
        all_match = True
        
        print(f"\n  各状态码Avg验证:")
        for status_str, tool_avg in tool_results.items():
            try:
                status = int(status_str)
            except ValueError:
                status = status_str
            
            if status in status_response_times:
                expected_avg = status_response_times[status]['sum'] / status_response_times[status]['count']
                
                # 允许微小的浮点误差
                if abs(tool_avg - expected_avg) < 0.01:
                    print(f"    状态码 {status}: 预期 {expected_avg:.2f}, 工具返回 {tool_avg:.2f} ✓")
                else:
                    print(f"    状态码 {status}: 预期 {expected_avg:.2f}, 工具返回 {tool_avg:.2f} ✗")
                    all_match = False
        
        if all_match:
            print(f"\n" + "=" * 70)
            print("Avg测试结果: ✓ 所有验证通过!")
            print("=" * 70)
            return True
        else:
            return False
        
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def test_missing_field_handling():
    """
    测试缺失分组字段的处理策略
    """
    print("\n" + "=" * 70)
    print("测试: 缺失分组字段处理策略验证")
    print("=" * 70)
    
    num_lines = 10000
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n步骤1: 生成 {num_lines} 行测试数据（包含5%缺失status字段的行）...")
        stats = generate_large_test_data(num_lines, temp_file_path, include_missing_field=True, missing_ratio=0.05)
        
        actual_counts = stats['status_counts']
        lines_without_status = stats['lines_without_status']
        
        print(f"  总行数: {num_lines}")
        print(f"  有效状态码行数: {sum(actual_counts.values())}")
        print(f"  缺失status字段行数: {lines_without_status}")
        
        # 测试策略1: ignore（忽略）
        print(f"\n\n测试策略1: --missing-field ignore (忽略缺失字段的行)")
        print("-" * 70)
        
        result_ignore = run_aggregator(
            temp_file_path, 
            'status', 
            'count',
            output_format='json',
            missing_field='ignore'
        )
        
        tool_counts_ignore = result_ignore.get('results', {})
        tool_total_ignore = sum(tool_counts_ignore.values())
        
        expected_total_ignore = sum(actual_counts.values())
        
        print(f"  预期总数（忽略缺失行）: {expected_total_ignore}")
        print(f"  实际总数: {tool_total_ignore}")
        
        if tool_total_ignore == expected_total_ignore:
            print("  ✓ 通过: ignore策略正确")
        else:
            print("  ✗ 失败: ignore策略不正确")
            return False
        
        # 测试策略2: group（归入单独分组）
        print(f"\n\n测试策略2: --missing-field group (归入单独分组)")
        print("-" * 70)
        
        missing_group_name = 'NO_STATUS'
        result_group = run_aggregator(
            temp_file_path, 
            'status', 
            'count',
            output_format='json',
            missing_field='group',
            missing_group_name=missing_group_name
        )
        
        tool_counts_group = result_group.get('results', {})
        tool_total_group = sum(tool_counts_group.values())
        
        expected_total_group = num_lines  # 应该包含所有行
        expected_missing_count = lines_without_status
        actual_missing_count = tool_counts_group.get(missing_group_name, 0)
        
        print(f"  预期总数（包含所有行）: {expected_total_group}")
        print(f"  实际总数: {tool_total_group}")
        print(f"  预期缺失分组计数: {expected_missing_count}")
        print(f"  实际缺失分组计数: {actual_missing_count}")
        
        if tool_total_group == expected_total_group and actual_missing_count == expected_missing_count:
            print("  ✓ 通过: group策略正确")
        else:
            print("  ✗ 失败: group策略不正确")
            return False
        
        # 测试策略3: null（作为null分组）
        print(f"\n\n测试策略3: --missing-field null (作为null分组)")
        print("-" * 70)
        
        result_null = run_aggregator(
            temp_file_path, 
            'status', 
            'count',
            output_format='json',
            missing_field='null'
        )
        
        tool_counts_null = result_null.get('results', {})
        tool_total_null = sum(tool_counts_null.values())
        
        expected_total_null = num_lines
        expected_null_count = lines_without_status
        actual_null_count = tool_counts_null.get('null', 0)
        
        print(f"  预期总数（包含所有行）: {expected_total_null}")
        print(f"  实际总数: {tool_total_null}")
        print(f"  预期null分组计数: {expected_null_count}")
        print(f"  实际null分组计数: {actual_null_count}")
        
        if tool_total_null == expected_total_null and actual_null_count == expected_null_count:
            print("  ✓ 通过: null策略正确")
        else:
            print("  ✗ 失败: null策略不正确")
            return False
        
        print(f"\n" + "=" * 70)
        print("缺失字段处理测试结果: ✓ 所有策略验证通过!")
        print("=" * 70)
        
        return True
        
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def test_recursive_option():
    """
    测试目录递归选项
    """
    print("\n" + "=" * 70)
    print("测试: 目录递归选项验证")
    print("=" * 70)
    
    # 创建临时目录结构
    temp_dir = tempfile.mkdtemp()
    sub_dir = os.path.join(temp_dir, 'subdir')
    os.makedirs(sub_dir)
    
    try:
        # 在根目录创建文件
        file1 = os.path.join(temp_dir, 'file1.json')
        with open(file1, 'w') as f:
            for _ in range(1000):
                f.write(json.dumps({'status': 200, 'response_time_ms': 100}) + '\n')
        
        # 在子目录创建文件
        file2 = os.path.join(sub_dir, 'file2.json')
        with open(file2, 'w') as f:
            for _ in range(500):
                f.write(json.dumps({'status': 404, 'response_time_ms': 200}) + '\n')
        
        print(f"\n测试场景:")
        print(f"  临时目录: {temp_dir}")
        print(f"  根目录文件: file1.json (1000行 status=200)")
        print(f"  子目录文件: subdir/file2.json (500行 status=404)")
        
        # 测试1: 默认递归
        print(f"\n\n测试1: 默认递归 (--no-recursive 未设置)")
        print("-" * 70)
        
        result_recursive = run_aggregator(
            temp_dir, 
            'status', 
            'count',
            output_format='json',
            missing_field='ignore'
        )
        
        tool_counts = result_recursive.get('results', {})
        total = sum(tool_counts.values())
        
        print(f"  预期总数: 1500 (1000 + 500)")
        print(f"  实际总数: {total}")
        print(f"  状态码200计数: {tool_counts.get('200', 0)} (预期: 1000)")
        print(f"  状态码404计数: {tool_counts.get('404', 0)} (预期: 500)")
        
        if (total == 1500 and 
            tool_counts.get('200', 0) == 1000 and 
            tool_counts.get('404', 0) == 500):
            print("  ✓ 通过: 递归处理正确")
        else:
            print("  ✗ 失败: 递归处理不正确")
            return False
        
        # 测试2: 不递归
        print(f"\n\n测试2: 不递归 (--no-recursive)")
        print("-" * 70)
        
        result_no_recursive = run_aggregator(
            temp_dir, 
            'status', 
            'count',
            output_format='json',
            missing_field='ignore',
            no_recursive=True
        )
        
        tool_counts_no = result_no_recursive.get('results', {})
        total_no = sum(tool_counts_no.values())
        
        print(f"  预期总数: 1000 (只处理根目录)")
        print(f"  实际总数: {total_no}")
        print(f"  状态码200计数: {tool_counts_no.get('200', 0)} (预期: 1000)")
        print(f"  状态码404计数: {tool_counts_no.get('404', 0)} (预期: 0)")
        
        if (total_no == 1000 and 
            tool_counts_no.get('200', 0) == 1000 and 
            tool_counts_no.get('404', 0) == 0):
            print("  ✓ 通过: 不递归处理正确")
        else:
            print("  ✗ 失败: 不递归处理不正确")
            return False
        
        print(f"\n" + "=" * 70)
        print("目录递归选项测试结果: ✓ 所有验证通过!")
        print("=" * 70)
        
        return True
        
    finally:
        # 清理临时目录
        shutil.rmtree(temp_dir, ignore_errors=True)


def main():
    """主函数"""
    print("\n" + "=" * 70)
    print("JSON行聚合统计工具测试（增强版）")
    print("=" * 70)
    
    all_passed = True
    
    # 运行所有测试
    tests = [
        ("Count聚合（10万行）", test_count_aggregation_large),
        ("Sum聚合（10万行）", test_sum_aggregation_large),
        ("Avg聚合（10万行）", test_avg_aggregation_large),
        ("缺失字段处理策略", test_missing_field_handling),
        ("目录递归选项", test_recursive_option),
    ]
    
    for test_name, test_func in tests:
        try:
            if not test_func():
                all_passed = False
        except Exception as e:
            print(f"\n错误: 测试 {test_name} 执行失败: {e}")
            import traceback
            traceback.print_exc()
            all_passed = False
    
    # 最终结果
    print("\n" + "=" * 70)
    print("最终测试结果")
    print("=" * 70)
    
    if all_passed:
        print("✓ 所有测试通过!")
        return 0
    else:
        print("✗ 部分测试失败!")
        return 1


if __name__ == '__main__':
    sys.exit(main())
