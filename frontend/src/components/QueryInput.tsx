import React, { useState } from "react";
import { Send, Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { Card } from "./ui/card";

interface QueryInputProps {
  onQuery: (question: string) => void;
  isLoading?: boolean;
}

const suggestedQuestions = [
  "2025年3月22日开停车企业有多少家？",
  "当前企业风险等级分布情况",
  "今日特种作业统计",
  "当前有哪些预警信息？",
  "动火作业最多的企业是哪家？",
  "红色风险企业有哪些？",
];

export function QueryInput({ onQuery, isLoading }: QueryInputProps) {
  const [question, setQuestion] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (question.trim() && !isLoading) {
      onQuery(question.trim());
      setQuestion("");
    }
  };

  const handleSuggestionClick = (suggestion: string) => {
    if (!isLoading) {
      onQuery(suggestion);
    }
  };

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4 animate-fade-in">
      <Card className="glass border-2">
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="space-y-2">
            <label className="text-sm font-medium text-foreground">
              请输入您的问题
            </label>
            <Textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="例如：2025年3月22日开停车企业有多少家？"
              className="min-h-[100px] resize-none text-base bg-background/50"
              disabled={isLoading}
            />
          </div>

          <div className="flex justify-between items-center">
            <p className="text-xs text-muted-foreground">
              💡 支持自然语言查询企业安全信息
            </p>
            <Button
              type="submit"
              disabled={!question.trim() || isLoading}
              size="lg"
              className="gap-2"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  查询中...
                </>
              ) : (
                <>
                  <Send className="h-4 w-4" />
                  提交查询
                </>
              )}
            </Button>
          </div>
        </form>
      </Card>

      <div className="space-y-2">
        <p className="text-sm font-medium text-muted-foreground">
          🎯 热门查询
        </p>
        <div className="flex flex-wrap gap-2">
          {suggestedQuestions.map((suggestion, index) => (
            <Button
              key={index}
              variant="outline"
              size="sm"
              onClick={() => handleSuggestionClick(suggestion)}
              disabled={isLoading}
              className="text-xs"
            >
              {suggestion}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}
