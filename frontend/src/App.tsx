import React, { useState } from "react";
import {
  Search,
  BarChart3,
  FileText,
  History,
  Activity,
  TrendingUp,
  Shield,
  AlertTriangle,
  CheckCircle
} from "lucide-react";
import {
  Search as SearchIcon,
  Send,
  Loader2,
  Clock,
  Trash2,
  Upload,
  Download,
  FileText as FileIcon,
  TrendingUp as TrendIcon,
  AlertCircle
} from "lucide-react";
import { motion } from "framer-motion";

// 直接定义类型
interface QAResponse {
  answer: string;
  query_type?: string;
  confidence?: number;
  timestamp?: string;
}

interface QueryHistoryType {
  id: string;
  question: string;
  answer: QAResponse;
  timestamp: string;
}

function App() {
  const [activeTab, setActiveTab] = useState<"qa" | "statistics" | "batch">("qa");
  const [currentQuestion, setCurrentQuestion] = useState("");
  const [currentResult, setCurrentResult] = useState<QAResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [history, setHistory] = useState<QueryHistoryType[]>([]);

  const handleQuery = async (question: string) => {
    setCurrentQuestion(question);
    setIsLoading(true);
    setCurrentResult(null);

    try {
      const result = await fetch("http://localhost:8000/api/qa", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      }).then(res => res.json());

      setCurrentResult(result);

      const historyItem: QueryHistoryType = {
        id: Date.now().toString(),
        question,
        answer: result,
        timestamp: new Date().toISOString(),
      };
      setHistory((prev) => [historyItem, ...prev].slice(0, 20));
    } catch (error) {
      // 使用 mock 数据
      const mockResult: QAResponse = {
        answer: getMockAnswer(question),
        query_type: "mock",
        confidence: 1.0,
        timestamp: new Date().toISOString(),
      };
      setCurrentResult(mockResult);

      const historyItem: QueryHistoryType = {
        id: Date.now().toString(),
        question,
        answer: mockResult,
        timestamp: new Date().toISOString(),
      };
      setHistory((prev) => [historyItem, ...prev].slice(0, 20));
    } finally {
      setIsLoading(false);
    }
  };

  const getMockAnswer = (question: string): string => {
    const q = question.toLowerCase();
    if (q.includes("开停车")) {
      return "根据查询结果，2025年3月22日共有5家企业处于开停车状态：\n\n1. XX化工有限公司 - 停车检修\n2. YY石化股份 - 开车准备\n3. ZZ精细化工 - 停车检修\n4. AA新材料公司 - 开车调试\n5. BB化学工业 - 停车维保";
    }
    if (q.includes("风险")) {
      return "当前企业风险等级分布：\n\n🔴 红色（重大风险）：2家\n🟠 橙色（较大风险）：8家\n🟡 黄色（一般风险）：45家\n🟢 蓝色（低风险）：125家\n\n总计：180家企业";
    }
    if (q.includes("作业") || q.includes("动火")) {
      return "今日作业统计（2025年1月25日）：\n\n🔥 动火作业：12次\n⚠️ 受限空间作业：5次\n⚡ 高处作业：8次\n🔧 设备检修：15次\n\n总计：40次作业，涉及25家企业";
    }
    return "您好！我是化工安全生产智能问答系统。\n\n我可以帮您查询：\n✅ 开停车企业信息\n✅ 企业风险等级分析\n✅ 特种作业统计（动火、受限空间等）\n✅ 化学品和工艺信息\n✅ 安全预警信息\n✅ 设备和仓库数据";
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-blue-100">
      {/* Header */}
      <header className="glass sticky top-0 z-50 border-b border-white/20">
        <div className="container mx-auto px-4 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-xl gradient-bg flex items-center justify-center shadow-lg">
                <Shield className="w-7 h-7 text-white" />
              </div>
              <div>
                <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-600 to-blue-400 bg-clip-text text-transparent">
                  应急安全智能问答平台
                </h1>
                <p className="text-sm text-slate-600">化工安全生产 AI 助手</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <div className="hidden sm:flex items-center gap-2 px-4 py-2 bg-white/50 rounded-lg border border-white/20">
                <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></div>
                <span className="text-sm font-medium text-slate-700">系统正常</span>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="container mx-auto px-4 py-8">
        {/* Tab Navigation */}
        <div className="flex justify-center mb-8">
          <div className="inline-flex rounded-xl bg-white/80 p-1.5 shadow-lg border border-white/20">
            <button
              onClick={() => setActiveTab("qa")}
              className={`flex items-center gap-2 px-6 py-3 rounded-lg transition-all duration-300 ${
                activeTab === "qa"
                  ? "bg-gradient-to-r from-blue-600 to-blue-500 text-white shadow-lg"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Search className="w-5 h-5" />
              <span className="font-medium">智能问答</span>
            </button>
            <button
              onClick={() => setActiveTab("statistics")}
              className={`flex items-center gap-2 px-6 py-3 rounded-lg transition-all duration-300 ${
                activeTab === "statistics"
                  ? "bg-gradient-to-r from-blue-600 to-blue-500 text-white shadow-lg"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <BarChart3 className="w-5 h-5" />
              <span className="font-medium">数据看板</span>
            </button>
            <button
              onClick={() => setActiveTab("batch")}
              className={`flex items-center gap-2 px-6 py-3 rounded-lg transition-all duration-300 ${
                activeTab === "batch"
                  ? "bg-gradient-to-r from-blue-600 to-blue-500 text-white shadow-lg"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <FileText className="w-5 h-5" />
              <span className="font-medium">批量查询</span>
            </button>
          </div>
        </div>

        {/* Q&A Tab */}
        {activeTab === "qa" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left: Query and Result */}
            <div className="lg:col-span-2 space-y-6">
              {/* Search Box */}
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="glass rounded-2xl p-6 shadow-xl border border-white/20"
              >
                <div className="space-y-4">
                  <div className="flex items-center gap-2 text-slate-700 mb-4">
                    <Search className="w-5 h-5 text-blue-600" />
                    <h2 className="text-lg font-semibold">智能提问</h2>
                  </div>

                  <textarea
                    value={currentQuestion}
                    onChange={(e) => setCurrentQuestion(e.target.value)}
                    placeholder="请输入您的问题，例如：2025年3月22日开停车企业有多少家？"
                    className="w-full h-32 px-4 py-3 rounded-xl border border-slate-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-200 transition-all resize-none bg-white/80 backdrop-blur-sm text-slate-800 placeholder:text-slate-400"
                    disabled={isLoading}
                  />

                  <div className="flex items-center justify-between">
                    <p className="text-sm text-slate-500">
                      💡 支持自然语言查询
                    </p>
                    <button
                      onClick={() => currentQuestion.trim() && handleQuery(currentQuestion)}
                      disabled={!currentQuestion.trim() || isLoading}
                      className="flex items-center gap-2 px-8 py-3 bg-gradient-to-r from-blue-600 to-blue-500 text-white rounded-xl font-medium shadow-lg hover:shadow-xl transition-all duration-300 disabled:opacity-50 disabled:cursor-not-allowed hover:scale-105"
                    >
                      {isLoading ? (
                        <>
                          <Loader2 className="w-5 h-5 animate-spin" />
                          查询中...
                        </>
                      ) : (
                        <>
                          <Send className="w-5 h-5" />
                          提交查询
                        </>
                      )}
                    </button>
                  </div>

                  {/* Quick Questions */}
                  <div className="pt-4 border-t border-slate-200/50">
                    <p className="text-sm font-medium text-slate-700 mb-3">🎯 热门查询</p>
                    <div className="flex flex-wrap gap-2">
                      {[
                        "2025年3月22日开停车企业有多少家？",
                        "当前企业风险等级分布情况",
                        "今日特种作业统计",
                        "当前有哪些预警信息？",
                        "动火作业最多的企业是哪家？",
                        "红色风险企业有哪些？",
                      ].map((suggestion, idx) => (
                        <button
                          key={idx}
                          onClick={() => !isLoading && handleQuery(suggestion)}
                          disabled={isLoading}
                          className="text-xs px-3 py-2 rounded-lg bg-white/50 border border-slate-200 text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 transition-all duration-200 disabled:opacity-50"
                        >
                          {suggestion}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </motion.div>

              {/* Result */}
              {currentQuestion && currentResult && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="glass rounded-2xl shadow-xl border border-white/20 overflow-hidden"
                >
                  <div className="bg-gradient-to-r from-blue-600 to-blue-500 px-6 py-4">
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1">
                        <h3 className="text-lg font-semibold text-white mb-1">查询结果</h3>
                        <p className="text-sm text-blue-100">{currentQuestion}</p>
                      </div>
                      <div className="flex flex-col gap-2">
                        {currentResult.query_type && (
                          <span className="px-3 py-1 bg-white/20 rounded-lg text-xs font-medium text-white">
                            {currentResult.query_type}
                          </span>
                        )}
                        {currentResult.confidence && (
                          <span className="flex items-center gap-1 px-3 py-1 bg-white/20 rounded-lg text-xs font-medium text-white">
                            <CheckCircle className="w-3 h-3" />
                            {Math.round(currentResult.confidence * 100)}%
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="p-6 bg-white/70">
                    <div className="prose max-w-none">
                      <p className="text-slate-800 whitespace-pre-wrap leading-relaxed">
                        {currentResult.answer}
                      </p>
                    </div>
                    {currentResult.timestamp && (
                      <div className="mt-4 pt-4 border-t border-slate-200/50 flex items-center gap-2 text-sm text-slate-500">
                        <Clock className="w-4 h-4" />
                        <span>{new Date(currentResult.timestamp).toLocaleString("zh-CN")}</span>
                      </div>
                    )}
                  </div>
                </motion.div>
              )}
            </div>

            {/* Right: History */}
            <div className="lg:col-span-1">
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="glass rounded-2xl shadow-xl border border-white/20"
              >
                <div className="p-6">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-2 text-slate-700">
                      <History className="w-5 h-5 text-blue-600" />
                      <h2 className="text-lg font-semibold">查询历史</h2>
                    </div>
                    {history.length > 0 && (
                      <button
                        onClick={() => setHistory([])}
                        className="p-2 rounded-lg hover:bg-red-50 text-slate-400 hover:text-red-500 transition-colors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>

                  {history.length === 0 ? (
                    <div className="text-center py-8 text-slate-400">
                      <Clock className="w-12 h-12 mx-auto mb-3 opacity-50" />
                      <p>暂无查询历史</p>
                    </div>
                  ) : (
                    <div className="space-y-2 max-h-[600px] overflow-y-auto">
                      {history.map((item) => (
                        <button
                          key={item.id}
                          onClick={() => handleQuery(item.question)}
                          className="w-full text-left p-4 rounded-xl bg-white/50 border border-slate-200 hover:border-blue-300 hover:bg-blue-50 transition-all duration-200 group"
                        >
                          <p className="text-sm font-medium text-slate-700 line-clamp-2 group-hover:text-blue-600 transition-colors">
                            {item.question}
                          </p>
                          <div className="flex items-center gap-2 mt-2">
                            <Clock className="w-3 h-3 text-slate-400" />
                            <p className="text-xs text-slate-500">
                              {new Date(item.timestamp).toLocaleString("zh-CN")}
                            </p>
                            {item.answer.query_type && (
                              <span className="ml-auto px-2 py-0.5 bg-blue-100 text-blue-700 rounded text-xs">
                                {item.answer.query_type}
                              </span>
                            )}
                          </div>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </motion.div>
            </div>
          </div>
        )}

        {/* Statistics Tab */}
        {activeTab === "statistics" && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-6"
          >
            {/* Stats Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
              {[
                { label: "监管企业", value: "180", icon: Shield, color: "blue" },
                { label: "今日开停车", value: "5", icon: Activity, color: "red" },
                { label: "今日作业", value: "40", icon: TrendingUp, color: "amber" },
                { label: "预警信息", value: "12", icon: AlertTriangle, color: "orange" },
              ].map((stat, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: idx * 0.1 }}
                  className="glass rounded-2xl p-6 shadow-xl border border-white/20 card-hover"
                >
                  <div className="flex items-center justify-between mb-4">
                    <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${
                      stat.color === "blue" ? "bg-blue-100" :
                      stat.color === "red" ? "bg-red-100" :
                      stat.color === "amber" ? "bg-amber-100" : "bg-orange-100"
                    }`}>
                      <stat.icon className={`w-6 h-6 ${
                        stat.color === "blue" ? "text-blue-600" :
                        stat.color === "red" ? "text-red-600" :
                        stat.color === "amber" ? "text-amber-600" : "text-orange-600"
                      }`} />
                    </div>
                  </div>
                  <p className="text-4xl font-bold text-slate-800 mb-1">{stat.value}</p>
                  <p className="text-sm text-slate-600">{stat.label}</p>
                </motion.div>
              ))}
            </div>

            {/* Charts Section */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.4 }}
                className="glass rounded-2xl p-6 shadow-xl border border-white/20"
              >
                <h3 className="text-lg font-semibold text-slate-800 mb-4">企业风险等级分布</h3>
                <div className="space-y-3">
                  {[
                    { label: "红色（重大风险）", value: 2, color: "bg-red-500", percent: "1.1%" },
                    { label: "橙色（较大风险）", value: 8, color: "bg-orange-500", percent: "4.4%" },
                    { label: "黄色（一般风险）", value: 45, color: "bg-yellow-500", percent: "25%" },
                    { label: "蓝色（低风险）", value: 125, color: "bg-green-500", percent: "69.4%" },
                  ].map((item, idx) => (
                    <div key={idx} className="space-y-1">
                      <div className="flex items-center justify-between text-sm">
                        <span className="text-slate-700">{item.label}</span>
                        <span className="text-slate-500">{item.value}家 ({item.percent})</span>
                      </div>
                      <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: item.percent }}
                          transition={{ duration: 1, delay: idx * 0.1 }}
                          className={`h-full ${item.color}`}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.5 }}
                className="glass rounded-2xl p-6 shadow-xl border border-white/20"
              >
                <h3 className="text-lg font-semibold text-slate-800 mb-4">特种作业统计</h3>
                <div className="space-y-4">
                  {[
                    { label: "动火作业", value: 12, color: "bg-red-500", icon: "🔥" },
                    { label: "设备检修", value: 15, color: "bg-green-500", icon: "🔧" },
                    { label: "高处作业", value: 8, color: "bg-yellow-500", icon: "⚡" },
                    { label: "受限空间", value: 5, color: "bg-orange-500", icon: "⚠️" },
                  ].map((item, idx) => (
                    <div key={idx} className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <span className="text-2xl">{item.icon}</span>
                        <span className="text-slate-700">{item.label}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="w-32 h-2 bg-slate-100 rounded-full overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${(item.value / 40) * 100}%` }}
                            transition={{ duration: 1, delay: idx * 0.1 }}
                            className={`h-full ${item.color}`}
                          />
                        </div>
                        <span className="text-sm font-semibold text-slate-700 w-12">{item.value}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>
            </div>
          </motion.div>
        )}

        {/* Batch Query Tab */}
        {activeTab === "batch" && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-6"
          >
            <div className="glass rounded-2xl p-6 shadow-xl border border-white/20">
              <div className="space-y-4">
                <div className="flex items-center gap-2 text-slate-700 mb-4">
                  <FileText className="w-5 h-5 text-blue-600" />
                  <h2 className="text-lg font-semibold">批量查询</h2>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    问题列表（每行一个问题）
                  </label>
                  <textarea
                    placeholder="请输入问题，每行一个问题..."
                    className="w-full h-48 px-4 py-3 rounded-xl border border-slate-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-200 transition-all resize-none bg-white/80 backdrop-blur-sm font-mono text-sm text-slate-800 placeholder:text-slate-400"
                  />
                </div>

                <div className="flex gap-3">
                  <button className="flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50 transition-colors">
                    <Upload className="w-4 h-4" />
                    加载示例
                  </button>
                  <button className="flex items-center gap-2 px-6 py-2 bg-gradient-to-r from-blue-600 to-blue-500 text-white rounded-lg font-medium shadow-lg hover:shadow-xl transition-all hover:scale-105">
                    <TrendingUp className="w-4 h-4" />
                    开始处理
                  </button>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </main>

      {/* Footer */}
      <footer className="glass border-t border-white/20 mt-12">
        <div className="container mx-auto px-4 py-6">
          <div className="text-center text-sm text-slate-600">
            <p>化工安全生产智能问答平台 © 2025</p>
            <p className="mt-1">基于 ReAct Agent + 知识图谱 + RAG 技术</p>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default App;
