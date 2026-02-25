import React, { useState } from "react";
import { Upload, Download, Loader2, FileText, CheckCircle2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { Badge } from "./ui/badge";
import { api } from "../services/api";

// 直接定义类型
interface QAResponse {
  answer: string;
  query_type?: string;
  confidence?: number;
  timestamp?: string;
}

export function BatchQuery() {
  const [questions, setQuestions] = useState("");
  const [results, setResults] = useState<Array<{ question: string; answer: QAResponse }>>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [processedCount, setProcessedCount] = useState(0);

  const handleProcess = async () => {
    const questionList = questions
      .split("\n")
      .map((q) => q.trim())
      .filter((q) => q.length > 0);

    if (questionList.length === 0) return;

    setIsProcessing(true);
    setResults([]);
    setProcessedCount(0);

    const newResults: Array<{ question: string; answer: QAResponse }> = [];

    for (let i = 0; i < questionList.length; i++) {
      try {
        const answer = await api.askQuestion(questionList[i]);
        newResults.push({ question: questionList[i], answer });
        setProcessedCount(i + 1);
      } catch (error) {
        newResults.push({
          question: questionList[i],
          answer: {
            answer: `查询失败: ${error instanceof Error ? error.message : "未知错误"}`,
          },
        });
      }
    }

    setResults(newResults);
    setIsProcessing(false);
  };

  const handleExport = () => {
    const csvContent =
      "data:text/csv;charset=utf-8," +
      "问题,答案,查询类型,置信度\n" +
      results
        .map(
          (r) =>
            `"${r.question}","${r.answer.answer.replace(/"/g, '""')}","${
              r.answer.query_type || ""
            }","${r.answer.confidence || ""}"`
        )
        .join("\n");

    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `查询结果_${new Date().toLocaleDateString()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const exampleQuestions = `2025年3月22日开停车企业有多少家？
当前企业风险等级分布情况
今日特种作业统计
当前有哪些预警信息？
动火作业最多的企业是哪家？
红色风险企业有哪些？
受限空间作业统计
化工工艺查询`;

  return (
    <div className="space-y-6">
      <Card className="glass border-2">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="h-6 w-6" />
            批量查询
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <label className="text-sm font-medium">问题列表（每行一个问题）</label>
            <Textarea
              value={questions}
              onChange={(e) => setQuestions(e.target.value)}
              placeholder="请输入问题，每行一个问题..."
              className="min-h-[200px] font-mono text-sm bg-background/50"
              disabled={isProcessing}
            />
          </div>

          <div className="flex gap-2">
            <Button
              onClick={() => setQuestions(exampleQuestions)}
              variant="outline"
              disabled={isProcessing}
            >
              加载示例
            </Button>
            <Button
              onClick={handleProcess}
              disabled={!questions.trim() || isProcessing}
              className="flex-1"
            >
              {isProcessing ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  处理中 ({processedCount})
                </>
              ) : (
                <>
                  <Upload className="h-4 w-4 mr-2" />
                  开始处理
                </>
              )}
            </Button>
          </div>

          {results.length > 0 && (
            <Button onClick={handleExport} variant="secondary" className="w-full">
              <Download className="h-4 w-4 mr-2" />
              导出结果 (CSV)
            </Button>
          )}
        </CardContent>
      </Card>

      {results.length > 0 && (
        <Card className="glass border-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CheckCircle2 className="h-6 w-6 text-green-500" />
              查询结果
              <Badge variant="secondary">{results.length} 条</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4 max-h-[600px] overflow-y-auto">
              {results.map((result, index) => (
                <div
                  key={index}
                  className="p-4 rounded-lg bg-muted/30 border space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-medium text-sm">{result.question}</p>
                    {result.answer.query_type && (
                      <Badge variant="outline" className="text-xs">
                        {result.answer.query_type}
                      </Badge>
                    )}
                  </div>
                  <p className="text-sm text-muted-foreground whitespace-pre-wrap">
                    {result.answer.answer}
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
