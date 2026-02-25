import React from "react";
import { Clock, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Badge } from "./ui/badge";
import { formatDateTime } from "../lib/utils";

// 直接定义类型，避免导入问题
interface QAResponse {
  answer: string;
  query_type?: string;
  confidence?: number;
  timestamp?: string;
}

interface QueryResultProps {
  question: string;
  result: QAResponse | null;
  isLoading: boolean;
}

const queryTypeLabels: Record<string, string> = {
  tabular: "表格查询",
  graph: "图谱查询",
  text: "文档检索",
  general: "通用问答",
  dual: "混合查询",
};

const queryTypeVariants: Record<string, any> = {
  tabular: "info",
  graph: "warning",
  text: "success",
  general: "secondary",
  dual: "default",
};

export function QueryResult({ question, result, isLoading }: QueryResultProps) {
  if (isLoading) {
    return (
      <Card className="glass border-2 animate-fade-in">
        <CardContent className="p-6">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 animate-pulse rounded-full bg-primary/20" />
            <div className="flex-1 space-y-2">
              <div className="h-4 animate-pulse rounded bg-muted" />
              <div className="h-3 animate-pulse rounded bg-muted w-3/4" />
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!result) {
    return null;
  }

  const confidence = result.confidence ? Math.round(result.confidence * 100) : null;

  return (
    <Card className="glass border-2 animate-slide-up overflow-hidden">
      <CardHeader className="bg-muted/30 border-b">
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 space-y-2">
            <CardTitle className="text-lg">查询结果</CardTitle>
            <p className="text-sm text-muted-foreground">{question}</p>
          </div>
          <div className="flex flex-col items-end gap-2">
            {result.query_type && (
              <Badge variant={queryTypeVariants[result.query_type] || "default"}>
                {queryTypeLabels[result.query_type] || result.query_type}
              </Badge>
            )}
            {confidence !== null && (
              <Badge
                variant={confidence >= 90 ? "success" : confidence >= 70 ? "warning" : "destructive"}
                className="gap-1"
              >
                {confidence >= 80 ? (
                  <CheckCircle2 className="h-3 w-3" />
                ) : (
                  <AlertCircle className="h-3 w-3" />
                )}
                置信度 {confidence}%
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-6">
        <div className="prose prose-invert max-w-none">
          <div className="whitespace-pre-wrap text-foreground leading-relaxed">
            {result.answer}
          </div>
        </div>

        {result.timestamp && (
          <div className="mt-6 flex items-center gap-2 text-xs text-muted-foreground border-t pt-4">
            <Clock className="h-3 w-3" />
            <span>查询时间：{formatDateTime(result.timestamp)}</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
