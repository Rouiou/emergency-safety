// 测试类型导出
import { QAResponse, QueryHistory } from './types';

const test: QAResponse = {
  answer: 'test',
  query_type: 'test',
  confidence: 0.9,
  timestamp: '2025-01-25'
};

console.log('✅ Types 导入成功:', test);

export {};
