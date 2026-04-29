#!/usr/bin/env python3
"""
测试数据生成脚本
生成10万行带随机status的JSON行日志文件
"""

import json
import random
import sys
import time
from datetime import datetime, timedelta


def generate_log_line(status_counts: dict = None) -> dict:
    """
    生成单行日志数据
    
    Args:
        status_counts: 状态码计数字典，用于跟踪生成的各状态数量
    
    Returns:
        包含日志数据的字典
    """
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
    
    # 根据权重选择状态码
    status_values = [s[0] for s in statuses]
    status_weights = [s[1] for s in statuses]
    status = random.choices(status_values, weights=status_weights, k=1)[0]
    
    # 更新计数
    if status_counts is not None:
        status_counts[status] = status_counts.get(status, 0) + 1
    
    # 生成随机请求路径
    paths = [
        '/api/users',
        '/api/orders',
        '/api/products',
        '/api/login',
        '/api/logout',
        '/api/profile',
        '/api/search',
        '/api/notifications',
        '/api/settings',
        '/api/analytics'
    ]
    path = random.choice(paths)
    
    # 生成随机响应时间 (10-1000ms)
    response_time = random.randint(10, 1000)
    
    # 生成随机时间戳 (过去24小时内)
    now = datetime.now()
    random_seconds = random.randint(0, 24 * 60 * 60)
    timestamp = (now - timedelta(seconds=random_seconds)).isoformat()
    
    # 生成随机请求方法
    methods = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']
    method = random.choice(methods)
    
    # 生成随机用户ID
    user_id = random.randint(1, 10000) if random.random() > 0.3 else None
    
    # 构建日志对象
    log_entry = {
        'timestamp': timestamp,
        'status': status,
        'method': method,
        'path': path,
        'response_time_ms': response_time
    }
    
    if user_id:
        log_entry['user_id'] = user_id
    
    return log_entry


def generate_test_file(output_file: str, num_lines: int = 100000) -> dict:
    """
    生成测试文件
    
    Args:
        output_file: 输出文件路径
        num_lines: 生成的行数
    
    Returns:
        各状态码的计数字典
    """
    status_counts = {}
    
    print(f"开始生成 {num_lines} 行测试数据...")
    print(f"输出文件: {output_file}")
    
    start_time = time.time()
    
    with open(output_file, 'w', encoding='utf-8') as f:
        for i in range(num_lines):
            log_entry = generate_log_line(status_counts)
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
            
            # 显示进度
            if (i + 1) % 10000 == 0:
                elapsed = time.time() - start_time
                print(f"已生成 {i + 1} 行 ({(i + 1) / num_lines * 100:.0f}%) - 耗时: {elapsed:.2f}秒")
    
    end_time = time.time()
    elapsed = end_time - start_time
    
    print(f"\n完成! 总计生成 {num_lines} 行")
    print(f"总耗时: {elapsed:.2f} 秒")
    print(f"平均速度: {num_lines / elapsed:.2f} 行/秒")
    
    # 显示状态码分布
    print("\n状态码分布:")
    print("-" * 40)
    sorted_statuses = sorted(status_counts.items(), key=lambda x: x[1], reverse=True)
    for status, count in sorted_statuses:
        percentage = (count / num_lines) * 100
        print(f"状态码 {status}: {count} 条 ({percentage:.2f}%)")
    
    return status_counts


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='生成JSON行格式的测试日志数据',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument('-o', '--output', default='test_logs.json',
                        help='输出文件路径 (默认: test_logs.json)')
    parser.add_argument('-n', '--num-lines', type=int, default=100000,
                        help='生成的行数 (默认: 100000)')
    parser.add_argument('-s', '--seed', type=int, default=None,
                        help='随机数种子 (默认: None，使用系统时间)')
    
    args = parser.parse_args()
    
    # 设置随机种子
    if args.seed is not None:
        random.seed(args.seed)
    
    # 生成测试数据
    status_counts = generate_test_file(args.output, args.num_lines)
    
    # 验证总数
    total_count = sum(status_counts.values())
    print(f"\n验证: 各状态码数量之和 = {total_count}")
    print(f"预期: {args.num_lines}")
    print(f"结果: {'✓ 通过' if total_count == args.num_lines else '✗ 失败'}")


if __name__ == '__main__':
    main()
