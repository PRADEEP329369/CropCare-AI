import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

export default function DashboardCharts({
  variant,
  data,
  dataKey,
  color
}) {
  if (variant === "sparkline") {
    return (
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 3, right: 0, bottom: 1, left: 0 }}
        >
          <Area
            type="monotone"
            dataKey={dataKey}
            stroke={color}
            strokeWidth={2}
            fill={color}
            fillOpacity={0.12}
            dot={false}
            activeDot={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data}>
        <defs>
          <linearGradient id="healthyFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#21865b" stopOpacity={0.22} />
            <stop offset="95%" stopColor="#21865b" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="diseasedFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity={0.2} />
            <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid
          strokeDasharray="3 3"
          vertical={false}
          stroke="#e8eee8"
        />
        <XAxis
          dataKey="date"
          tickLine={false}
          axisLine={false}
          minTickGap={20}
          tick={{ fill: "#718078", fontSize: 12 }}
        />
        <YAxis
          allowDecimals={false}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "#718078", fontSize: 12 }}
        />
        <Tooltip
          cursor={{ stroke: "#d8e5d9", strokeDasharray: "4 4" }}
          contentStyle={{
            border: "1px solid #e1e9e1",
            borderRadius: "12px",
            boxShadow: "0 8px 24px rgba(27, 65, 44, 0.1)"
          }}
        />
        <Legend
          verticalAlign="top"
          align="right"
          height={34}
          iconType="circle"
        />
        <Area
          type="monotone"
          dataKey="healthy"
          name="Healthy"
          stroke="#21865b"
          strokeWidth={2.5}
          fill="url(#healthyFill)"
          activeDot={{ r: 5 }}
        />
        <Area
          type="monotone"
          dataKey="diseased"
          name="Disease classifications"
          stroke="#e59a25"
          strokeWidth={2.5}
          fill="url(#diseasedFill)"
          activeDot={{ r: 5 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
