import axios from "axios";
import type { QAResponse } from "../types";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // 增加到120秒
  headers: {
    "Content-Type": "application/json",
  },
});

// Request interceptor
apiClient.interceptors.request.use(
  (config) => {
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const message = error.response?.data?.detail || error.message || "请求失败";
    console.error("API Error:", message);
    return Promise.reject(new Error(message));
  }
);

export const qaApi = {
  // Single question query
  async askQuestion(question: string): Promise<QAResponse> {
    const response = await apiClient.post<QAResponse>("/api/qa", {
      question,
    });
    return response.data;
  },

  // Batch query
  async batchAsk(questions: string[]): Promise<QAResponse[]> {
    const response = await apiClient.post<QAResponse[]>("/api/qa/batch", {
      questions,
    });
    return response.data;
  },

  // Get statistics
  async getStatistics(): Promise<any> {
    const response = await apiClient.get("/api/statistics");
    return response.data;
  },

  // Get enterprise list
  async getEnterprises(params?: {
    page?: number;
    page_size?: number;
    risk_level?: string;
    status?: string;
  }): Promise<any> {
    const response = await apiClient.get("/api/enterprises", { params });
    return response.data;
  },

  // Get work statistics
  async getWorkStatistics(startDate?: string, endDate?: string): Promise<any> {
    const response = await apiClient.get("/api/work-statistics", {
      params: { start_date: startDate, end_date: endDate },
    });
    return response.data;
  },

  // Get warnings
  async getWarnings(params?: {
    page?: number;
    page_size?: number;
    level?: string;
  }): Promise<any> {
    const response = await apiClient.get("/api/warnings", { params });
    return response.data;
  },
};

// Mock API for development (when backend is not available)
export const mockApi = {
  async askQuestion(question: string): Promise<QAResponse> {
    // Simulate network delay
    await new Promise((resolve) => setTimeout(resolve, 1000));

    // Mock responses based on question keywords
    const lowerQuestion = question.toLowerCase();

    if (lowerQuestion.includes("开停车") || lowerQuestion.includes("开停工")) {
      return {
        answer: "根据查询结果，2025年3月22日共有5家企业处于开停车状态：\n\n1. XX化工有限公司 - 停车检修\n2. YY石化股份 - 开车准备\n3. ZZ精细化工 - 停车检修\n4. AA新材料公司 - 开车调试\n5. BB化学工业 - 停车维保",
        query_type: "tabular",
        confidence: 0.95,
        timestamp: new Date().toISOString(),
      };
    }

    if (lowerQuestion.includes("风险") || lowerQuestion.includes("等级")) {
      return {
        answer: "当前企业风险等级分布：\n\n🔴 红色（重大风险）：2家\n🟠 橙色（较大风险）：8家\n🟡 黄色（一般风险）：45家\n🟢 蓝色（低风险）：125家\n\n总计：180家企业",
        query_type: "tabular",
        confidence: 0.92,
        timestamp: new Date().toISOString(),
      };
    }

    if (lowerQuestion.includes("作业") || lowerQuestion.includes("动火")) {
      return {
        answer: "今日作业统计（2025年1月25日）：\n\n🔥 动火作业：12次\n⚠️ 受限空间作业：5次\n⚡ 高处作业：8次\n🔧 设备检修：15次\n\n总计：40次作业，涉及25家企业",
        query_type: "tabular",
        confidence: 0.89,
        timestamp: new Date().toISOString(),
      };
    }

    if (lowerQuestion.includes("预警") || lowerQuestion.includes("警告")) {
      return {
        answer: "当前预警信息：\n\n⚠️ 一级预警：1条\n- XX化工：温度异常升高\n\n🔔 二级预警：3条\n- YY石化：压力超标\n- ZZ化工：液位过低\n- AA公司：设备振动异常\n\n三级预警：8条",
        query_type: "graph",
        confidence: 0.87,
        timestamp: new Date().toISOString(),
      };
    }

    // Default response
    return {
      answer: "您好！我是化工安全生产智能问答系统。\n\n我可以帮您查询：\n✅ 开停车企业信息\n✅ 企业风险等级分析\n✅ 特种作业统计（动火、受限空间等）\n✅ 化学品和工艺信息\n✅ 安全预警信息\n✅ 设备和仓库数据\n\n请提供更具体的问题，我将为您提供详细的数据分析。",
      query_type: "general",
      confidence: 0.75,
      timestamp: new Date().toISOString(),
    };
  },
};

// Export main API (use mock when VITE_USE_MOCK=true)
export const api =
  import.meta.env.VITE_USE_MOCK === "true" ? mockApi : qaApi;
