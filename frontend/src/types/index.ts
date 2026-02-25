export interface QAResponse {
  answer: string;
  query_type?: string;
  confidence?: number;
  sources?: string[];
  data?: any;
  timestamp?: string;
}

export interface QueryHistory {
  id: string;
  question: string;
  answer: QAResponse;
  timestamp: string;
}

export interface ChartData {
  name: string;
  value: number;
  [key: string]: any;
}

export interface EnterpriseData {
  id: string;
  name: string;
  risk_level: string;
  status: string;
  check_status: number;
  delete_status: number;
}

export interface WorkStatistics {
  date: string;
  work_type: string;
  count: number;
  enterprise_count: number;
}

export interface WarningData {
  id: string;
  enterprise_id: string;
  enterprise_name: string;
  warning_type: string;
  warning_level: string;
  timestamp: string;
  description: string;
}
