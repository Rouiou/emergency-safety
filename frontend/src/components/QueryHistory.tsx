import React from "react";
import { Clock, Trash2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import { formatDateTime } from "../lib/utils";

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

interface QueryHistoryProps {
  history: QueryHistoryType[];
  onSelectHistory: (question: string) => void;
  onClearHistory: () => void;
}

export function QueryHistory({
  history,
  onSelectHistory,
  onClearHistory,
}: QueryHistoryProps) {
  if (history.length === 0) {
    return (
      <Card className="glass">
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Clock className="h-5 w-5" />
            查询历史
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground text-center py-4">
            暂无查询历史
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="glass">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg flex items-center gap-2">
            <Clock className="h-5 w-5" />
            查询历史
            <Badge variant="secondary">{history.length}</Badge>
          </CardTitle>
          <Button
            variant="ghost"
            size="sm"
            onClick={onClearHistory}
            className="text-destructive hover:text-destructive"
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-2 max-h-[400px] overflow-y-auto">
          {history.map((item) => (
            <button
              key={item.id}
              onClick={() => onSelectHistory(item.question)}
              className="w-full text-left p-3 rounded-lg hover:bg-muted/50 transition-colors group"
            >
              <p className="text-sm font-medium text-foreground line-clamp-2 group-hover:text-primary">
                {item.question}
              </p>
              <div className="flex items-center gap-2 mt-1">
                <p className="text-xs text-muted-foreground">
                  {formatDateTime(item.timestamp)}
                </p>
                {item.answer.query_type && (
                  <Badge variant="outline" className="text-xs">
                    {item.answer.query_type}
                  </Badge>
                )}
              </div>
            </button>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
