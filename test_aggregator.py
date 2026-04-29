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


def run_aggregator(input_file: str, group_field: str, agg_func: str, 
                    output_format: str = 'json', value_field: str = None) -> dict:
    """
    运行json_aggregator工具
    
    Args:
        input_file: 输入文件路径
        group_field: 分组字段
        agg_func: 聚合函数
        output_format: 输出格式
        value_field: 值字段名 (sum/avg聚合时需要)
    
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
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"错误: 工具执行失败")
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


def generate_test_data(num_lines: int, output_file: str) -> dict:
    """
    生成测试数据并返回实际的状态码计数
    
    Args:
        num_lines: 生成的行数
        output_file: 输出文件路径
    
    Returns:
        实际的状态码计数字典
    """
    import random
    from datetime import datetime, timedelta
    
    status_counts = {}
    
    # 常见的HTTP状态码及权重
    statuses = [
        (200, 0.7),    # 成功 - 70%
        (201, 0.05),   # 已创建 - 5%
        (301, 0.03),   # 永久重定向 - 3%
        (302, 0.02),   # 临时重定向 - 2%
        (400, 0.05),   # 错误请求 - 5%
        (401, 0.02),   # 未授权 - 2%
        (403, 0.02),   # 禁止访问 - 2%
        (404, 0.05),   # 未找到 - 5%
        (500, 0.03),   # 服务器内部错误 - 3%
        (502, 0.02),   # 网关错误 - 2%
        (503, 0.01),   # 服务不可用 - 1%
    ]
    
    status_values = [s[0] for s in statuses]
    status_weights = [s[1] for s in statuses]
    
    with open(output_file, 'w', encoding='utf-8') as f:
        for _ in range(num_lines):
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
            
            log_entry = {
                'timestamp': timestamp,
                'status': status,
                'method': method,
                'path': path,
                'response_time_ms': response_time
            }
            
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    
    return status_counts


def test_count_aggregation():
    """
    测试count聚合功能
    验证各status的数量之和是否为10万
    """
    print("=" * 60)
    print("测试: Count聚合功能验证")
    print("=" * 60)
    
    num_lines = 100000
    
    # 创建临时文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n步骤1: 生成 {num_lines} 行测试数据...")
        actual_counts = generate_test_data(num_lines, temp_file_path)
        
        # 验证生成的数据总数
        actual_total = sum(actual_counts.values())
        print(f"  实际生成行数: {actual_total}")
        print(f"  状态码种类: {len(actual_counts)} 种")
        
        print(f"\n步骤2: 运行json_aggregator工具按status字段计数...")
        result = run_aggregator(temp_file_path, 'status', 'count')
        
        # 获取工具返回的结果
        tool_results = result.get('results', {})
        
        # 将键转换为整数（因为JSON键是字符串）
        tool_counts = {}
        for key, value in tool_results.items():
            try:
                # 尝试转换为整数（状态码）
                int_key = int(key)
                tool_counts[int_key] = value
            except ValueError:
                # 如果转换失败，保持原键
                tool_counts[key] = value
        
        print(f"  工具返回结果: {tool_counts}")
        
        print(f"\n步骤3: 验证结果正确性...")
        
        # 验证1: 总数是否为10万
        tool_total = sum(tool_counts.values())
        print(f"\n  验证1: 总数验证")
        print(f"    预期总数: {num_lines}")
        print(f"    实际总数: {tool_total}")
        
        if tool_total == num_lines:
            print("    ✓ 通过: 总数正确")
        else:
            print("    ✗ 失败: 总数不正确!")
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
        
        # 验证3: 输出格式验证
        print(f"\n  验证3: 输出格式验证")
        expected_fields = ['group_field', 'aggregation', 'results']
        has_all_fields = all(field in result for field in expected_fields)
        
        if has_all_fields:
            print("    ✓ 通过: 输出包含所有必需字段")
            print(f"      - group_field: {result.get('group_field')}")
            print(f"      - aggregation: {result.get('aggregation')}")
            print(f"      - results: {len(result.get('results', {}))} 个结果")
        else:
            print("    ✗ 失败: 输出缺少必需字段")
            return False
        
        print(f"\n" + "=" * 60)
        print("测试结果: ✓ 所有验证通过!")
        print("=" * 60)
        
        # 显示详细统计
        print(f"\n详细统计:")
        print("-" * 40)
        sorted_actual = sorted(actual_counts.items(), key=lambda x: x[1], reverse=True)
        for status, count in sorted_actual:
            percentage = (count / num_lines) * 100
            print(f"状态码 {status}: {count} 条 ({percentage:.2f}%)")
        
        return True
        
    finally:
        # 清理临时文件
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def test_other_aggregations():
    """
    测试其他聚合功能（sum和avg）
    """
    print("\n" + "=" * 60)
    print("测试: Sum和Avg聚合功能验证")
    print("=" * 60)
    
    # 创建简单测试数据
    test_data = [
        {"status": 200, "response_time_ms": 100},
        {"status": 200, "response_time_ms": 200},
        {"status": 200, "response_time_ms": 300},
        {"status": 404, "response_time_ms": 50},
        {"status": 404, "response_time_ms": 150},
        {"status": 500, "response_time_ms": 1000},
    ]
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as tmp_file:
        for entry in test_data:
            tmp_file.write(json.dumps(entry) + '\n')
        temp_file_path = tmp_file.name
    
    try:
        print(f"\n测试Sum聚合:")
        
        # 测试sum
        sum_json = run_aggregator(
            temp_file_path, 
            'status', 
            'sum',
            output_format='json',
            value_field='response_time_ms'
        )
        
        print(f"  预期: 200=600, 404=200, 500=1000")
        print(f"  实际: {sum_json['results']}")
        
        # 验证sum结果
        expected_sums = {'200': 600, '404': 200, '500': 1000}
        actual_sums = sum_json['results']
        
        sum_match = all(
            actual_sums.get(str(k), 0) == v 
            for k, v in expected_sums.items()
        )
        
        if sum_match:
            print("  ✓ 通过: Sum聚合正确")
        else:
            print("  ✗ 失败: Sum聚合不正确")
            return False
        
        # 测试avg
        print(f"\n测试Avg聚合:")
        avg_json = run_aggregator(
            temp_file_path, 
            'status', 
            'avg',
            output_format='json',
            value_field='response_time_ms'
        )
        
        print(f"  预期: 200=200, 404=100, 500=1000")
        print(f"  实际: {avg_json['results']}")
        
        # 验证avg结果
        expected_avgs = {'200': 200.0, '404': 100.0, '500': 1000.0}
        actual_avgs = avg_json['results']
        
        avg_match = all(
            abs(actual_avgs.get(str(k), 0) - v) < 0.001 
            for k, v in expected_avgs.items()
        )
        
        if avg_match:
            print("  ✓ 通过: Avg聚合正确")
        else:
            print("  ✗ 失败: Avg聚合不正确")
            return False
        
        print(f"\n" + "=" * 60)
        print("Sum和Avg测试结果: ✓ 所有验证通过!")
        print("=" * 60)
        
        return True
        
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


def main():
    """主函数"""
    print("\n" + "=" * 60)
    print("JSON行聚合统计工具测试")
    print("=" * 60)
    
    # 运行主要测试
    count_test_passed = test_count_aggregation()
    
    # 运行其他聚合测试
    other_test_passed = test_other_aggregations()
    
    # 最终结果
    print("\n" + "=" * 60)
    print("最终测试结果")
    print("=" * 60)
    
    if count_test_passed and other_test_passed:
        print("✓ 所有测试通过!")
        return 0
    else:
        print("✗ 部分测试失败!")
        return 1


if __name__ == '__main__':
    sys.exit(main())
