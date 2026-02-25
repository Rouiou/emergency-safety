import React, { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Badge } from "./ui/badge";

interface StatisticsData {
  riskDistribution: {
    name: string;
    value: number;
    color: string;
  }[];
  workStatistics: {
    date: string;
    动火作业: number;
    受限空间: number;
    高处作业: number;
    设备检修: number;
  }[];
  enterpriseTrends: {
    month: string;
    开车: number;
    停车: number;
  }[];
}

const COLORS = ["#ef4444", "#f97316", "#eab308", "#22c55e"];

const mockRiskData = [
  { name: "红色（重大）", value: 2, color: "#ef4444" },
  { name: "橙色（较大）", value: 8, color: "#f97316" },
  { name: "黄色（一般）", value: 45, color: "#eab308" },
  { name: "蓝色（低风险）", value: 125, color: "#22c55e" },
];

const mockWorkData = [
  { date: "1月20日", 动火作业: 10, 受限空间: 5, 高处作业: 8, 设备检修: 12 },
  { date: "1月21日", 动火作业: 12, 受限空间: 6, 高处作业: 10, 设备检修: 15 },
  { date: "1月22日", 动火作业: 8, 受限空间: 4, 高处作业: 6, 设备检修: 10 },
  { date: "1月23日", 动火作业: 15, 受限空间: 8, 高处作业: 12, 设备检修: 18 },
  { date: "1月24日", 动火作业: 12, 受限空间: 5, 高处作业: 8, 设备检修: 15 },
  { date: "1月25日", 动火作业: 12, 受限空间: 5, 高处作业: 8, 设备检修: 15 },
];

const mockTrendData = [
  { month: "10月", 开车: 3, 停车: 2 },
  { month: "11月", 开车: 5, 停车: 3 },
  { month: "12月", 开车: 4, 停车: 4 },
  { month: "1月", 开车: 6, 停车: 2 },
];

export function StatisticsDashboard() {
  const [stats, setStats] = useState<StatisticsData>({
    riskDistribution: mockRiskData,
    workStatistics: mockWorkData,
    enterpriseTrends: mockTrendData,
  });

  const totalEnterprises = mockRiskData.reduce((sum, item) => sum + item.value, 0);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-bold">数据统计看板</h2>
          <p className="text-muted-foreground mt-1">企业安全生产实时数据</p>
        </div>
        <Badge variant="outline" className="text-sm px-3 py-1">
          实时更新
        </Badge>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Risk Distribution Card */}
        <Card className="glass border-2 col-span-1">
          <CardHeader>
            <CardTitle className="text-lg">企业风险等级分布</CardTitle>
            <p className="text-sm text-muted-foreground">
              总计 {totalEnterprises} 家企业
            </p>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <PieChart>
                <Pie
                  data={stats.riskDistribution}
                  cx="50%"
                  cy="50%"
                  labelLine={false}
                  label={(entry) => `${entry.name} ${entry.value}家`}
                  outerRadius={80}
                  fill="#8884d8"
                  dataKey="value"
                >
                  {stats.riskDistribution.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Work Statistics Card */}
        <Card className="glass border-2 col-span-1 md:col-span-2">
          <CardHeader>
            <CardTitle className="text-lg">特种作业统计趋势</CardTitle>
            <p className="text-sm text-muted-foreground">近6天作业次数</p>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={stats.workStatistics}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="date" stroke="hsl(var(--muted-foreground))" />
                <YAxis stroke="hsl(var(--muted-foreground))" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(var(--card))",
                    border: "1px solid hsl(var(--border))",
                    borderRadius: "8px",
                  }}
                />
                <Legend />
                <Bar dataKey="动火作业" fill="#ef4444" radius={[4, 4, 0, 0]} />
                <Bar dataKey="受限空间" fill="#f97316" radius={[4, 4, 0, 0]} />
                <Bar dataKey="高处作业" fill="#eab308" radius={[4, 4, 0, 0]} />
                <Bar dataKey="设备检修" fill="#22c55e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Enterprise Trends Card */}
      <Card className="glass border-2">
        <CardHeader>
          <CardTitle className="text-lg">开停车趋势分析</CardTitle>
          <p className="text-sm text-muted-foreground">月度开停车企业数量</p>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={stats.enterpriseTrends}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
              <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" />
              <YAxis stroke="hsl(var(--muted-foreground))" />
              <Tooltip
                contentStyle={{
                  backgroundColor: "hsl(var(--card))",
                  border: "1px solid hsl(var(--border))",
                  borderRadius: "8px",
                }}
              />
              <Legend />
              <Line
                type="monotone"
                dataKey="开车"
                stroke="#22c55e"
                strokeWidth={2}
                dot={{ r: 4 }}
              />
              <Line
                type="monotone"
                dataKey="停车"
                stroke="#ef4444"
                strokeWidth={2}
                dot={{ r: 4 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      {/* Quick Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card className="glass border-2">
          <CardContent className="pt-6">
            <div className="text-center">
              <p className="text-3xl font-bold text-foreground">180</p>
              <p className="text-sm text-muted-foreground mt-1">监管企业</p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass border-2">
          <CardContent className="pt-6">
            <div className="text-center">
              <p className="text-3xl font-bold text-red-500">5</p>
              <p className="text-sm text-muted-foreground mt-1">今日开停车</p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass border-2">
          <CardContent className="pt-6">
            <div className="text-center">
              <p className="text-3xl font-bold text-yellow-500">40</p>
              <p className="text-sm text-muted-foreground mt-1">今日作业</p>
            </div>
          </CardContent>
        </Card>

        <Card className="glass border-2">
          <CardContent className="pt-6">
            <div className="text-center">
              <p className="text-3xl font-bold text-orange-500">12</p>
              <p className="text-sm text-muted-foreground mt-1">预警信息</p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
