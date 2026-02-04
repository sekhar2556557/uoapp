import { useState, useEffect } from 'react';
import {
  Card,
  Row,
  Col,
  DatePicker,
  Button,
  Typography,
  Statistic,
  Table,
  Tag,
  Progress,
  Tooltip,
  Space,
  Tabs,
  Select,
  message,
  Spin,
  Alert,
} from 'antd';
import {
  DashboardOutlined,
  AlertOutlined,
  UserOutlined,
  LineChartOutlined,
  ReloadOutlined,
  WarningOutlined,
  TeamOutlined,
  DownloadOutlined,
  ExperimentOutlined,
} from '@ant-design/icons';
import { Line, Column, Pie } from '@ant-design/charts';
import dayjs from 'dayjs';
import { analyticsService, exportService } from '../services';

const { Title, Text } = Typography;
const { RangePicker } = DatePicker;
const { TabPane } = Tabs;

interface KPIs {
  total_measurements: number;
  active_patients: number;
  total_fluid_input_ml: number;
  total_urine_output_ml: number;
  net_balance_ml: number;
  total_alerts: number;
  critical_alerts: number;
  unacknowledged_alerts: number;
  compliance_score: number;
}

interface RiskPatient {
  patient_id: string;
  risk_score: number;
  risk_level: string;
  factors: string[];
}

interface StaffPerformance {
  user_id: string;
  name: string;
  role: string;
  measurement_count: number;
  patient_count: number;
}

const Analytics = () => {
  const [loading, setLoading] = useState(false);
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs, dayjs.Dayjs]>([
    dayjs().subtract(30, 'day'),
    dayjs(),
  ]);
  const [kpis, setKpis] = useState<KPIs | null>(null);
  const [trends, setTrends] = useState<{ date: string; metrics: Record<string, number> }[]>([]);
  const [alertsSummary, setAlertsSummary] = useState<{ by_severity: Record<string, number>; by_type: Record<string, number> } | null>(null);
  const [riskPatients, setRiskPatients] = useState<RiskPatient[]>([]);
  const [staffPerformance, setStaffPerformance] = useState<StaffPerformance[]>([]);
  const [realTimeData, setRealTimeData] = useState<{ summary: { measurements: number; alerts: number; unacknowledged_alerts: number } } | null>(null);

  const loadDashboardData = async () => {
    setLoading(true);
    try {
      const data = await analyticsService.getDashboard({
        start_date: dateRange[0].format('YYYY-MM-DD'),
        end_date: dateRange[1].format('YYYY-MM-DD'),
      });
      setKpis(data.kpis);
      setTrends(data.trends || []);
      setAlertsSummary(data.alerts_summary);
      setRiskPatients(data.top_patients_at_risk || []);
    } catch (error) {
      message.error('Failed to load analytics data');
    }
    setLoading(false);
  };

  const loadStaffPerformance = async () => {
    try {
      const data = await analyticsService.getStaffPerformance(
        dateRange[0].format('YYYY-MM-DD'),
        dateRange[1].format('YYYY-MM-DD')
      );
      setStaffPerformance(data);
    } catch (error) {
      // Staff performance may be restricted to certain roles
      console.log('Staff performance not available');
    }
  };

  const loadRealTimeData = async () => {
    try {
      const data = await analyticsService.getRealTimeActivity(1);
      setRealTimeData(data);
    } catch (error) {
      console.log('Real-time data not available');
    }
  };

  useEffect(() => {
    loadDashboardData();
    loadStaffPerformance();
    loadRealTimeData();
    
    // Refresh real-time data every 30 seconds
    const interval = setInterval(loadRealTimeData, 30000);
    return () => clearInterval(interval);
  }, []);

  const handleDateChange = (dates: [dayjs.Dayjs, dayjs.Dayjs] | null) => {
    if (dates) {
      setDateRange(dates);
    }
  };

  const handleExport = async (format: 'excel' | 'csv') => {
    try {
      const blob = await exportService.quickExportMeasurements(
        dateRange[1].diff(dateRange[0], 'day'),
        format
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `analytics_export_${dayjs().format('YYYY-MM-DD')}.${format === 'excel' ? 'xlsx' : 'csv'}`;
      a.click();
      URL.revokeObjectURL(url);
      message.success('Export downloaded');
    } catch (error) {
      message.error('Export failed');
    }
  };

  // Chart configurations
  const trendChartData = trends.flatMap((t) => [
    { date: t.date, value: t.metrics?.measurement_count || 0, type: 'Measurements' },
    { date: t.date, value: t.metrics?.patient_count || 0, type: 'Patients' },
  ]);

  const lineConfig = {
    data: trendChartData,
    xField: 'date',
    yField: 'value',
    seriesField: 'type',
    color: ['#1890ff', '#52c41a'],
    smooth: true,
    legend: { position: 'top' as const },
  };

  const alertPieData = alertsSummary ? Object.entries(alertsSummary.by_severity).map(([key, value]) => ({
    type: key,
    value: value as number,
  })) : [];

  const pieConfig = {
    data: alertPieData,
    angleField: 'value',
    colorField: 'type',
    color: ({ type }: { type: string }) => {
      const colors: Record<string, string> = {
        red: '#ff4d4f',
        yellow: '#faad14',
        green: '#52c41a',
      };
      return colors[type] || '#1890ff';
    },
    radius: 0.8,
    label: {
      type: 'outer',
      content: '{name}: {value}',
    },
  };

  const staffChartConfig = {
    data: staffPerformance.slice(0, 10),
    xField: 'name',
    yField: 'measurement_count',
    color: '#1890ff',
    label: {
      position: 'middle' as const,
      style: { fill: '#fff' },
    },
  };

  const riskColumns = [
    {
      title: 'Patient ID',
      dataIndex: 'patient_id',
      key: 'patient_id',
    },
    {
      title: 'Risk Score',
      dataIndex: 'risk_score',
      key: 'risk_score',
      render: (score: number) => (
        <Progress
          percent={Math.round(score * 100)}
          size="small"
          strokeColor={score > 0.7 ? '#ff4d4f' : score > 0.4 ? '#faad14' : '#52c41a'}
          format={(percent) => `${percent}%`}
        />
      ),
    },
    {
      title: 'Risk Level',
      dataIndex: 'risk_level',
      key: 'risk_level',
      render: (level: string) => {
        const colors: Record<string, string> = {
          critical: 'red',
          high: 'orange',
          moderate: 'gold',
          low: 'green',
        };
        return <Tag color={colors[level] || 'default'}>{level.toUpperCase()}</Tag>;
      },
    },
    {
      title: 'Top Factors',
      dataIndex: 'factors',
      key: 'factors',
      render: (factors: string[]) => (
        <Space wrap>
          {factors?.slice(0, 2).map((f, i) => (
            <Tag key={i} color="blue">{f}</Tag>
          ))}
        </Space>
      ),
    },
  ];

  const staffColumns = [
    {
      title: 'Staff Member',
      dataIndex: 'name',
      key: 'name',
    },
    {
      title: 'Role',
      dataIndex: 'role',
      key: 'role',
      render: (role: string) => <Tag>{role}</Tag>,
    },
    {
      title: 'Measurements',
      dataIndex: 'measurement_count',
      key: 'measurement_count',
      sorter: (a: StaffPerformance, b: StaffPerformance) => a.measurement_count - b.measurement_count,
    },
    {
      title: 'Patients',
      dataIndex: 'patient_count',
      key: 'patient_count',
    },
  ];

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={3}>
            <DashboardOutlined /> Enterprise Analytics Dashboard
          </Title>
        </Col>
        <Col>
          <Space>
            <RangePicker
              value={dateRange}
              onChange={handleDateChange as (dates: unknown) => void}
              allowClear={false}
            />
            <Button type="primary" icon={<ReloadOutlined />} onClick={loadDashboardData} loading={loading}>
              Refresh
            </Button>
            <Button icon={<DownloadOutlined />} onClick={() => handleExport('excel')}>
              Export Excel
            </Button>
          </Space>
        </Col>
      </Row>

      {/* Real-time Indicator */}
      {realTimeData && (
        <Alert
          type="info"
          showIcon
          icon={<ExperimentOutlined />}
          message={
            <Space>
              <Text>Last hour activity:</Text>
              <Tag color="blue">{realTimeData.summary.measurements} measurements</Tag>
              <Tag color={realTimeData.summary.unacknowledged_alerts > 0 ? 'red' : 'green'}>
                {realTimeData.summary.unacknowledged_alerts} unacknowledged alerts
              </Tag>
            </Space>
          }
          style={{ marginBottom: 16 }}
        />
      )}

      <Spin spinning={loading}>
        {/* KPI Cards */}
        <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic
                title="Total Measurements"
                value={kpis?.total_measurements || 0}
                prefix={<LineChartOutlined />}
                valueStyle={{ color: '#1890ff' }}
              />
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic
                title="Active Patients"
                value={kpis?.active_patients || 0}
                prefix={<UserOutlined />}
                valueStyle={{ color: '#52c41a' }}
              />
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic
                title="Critical Alerts"
                value={kpis?.critical_alerts || 0}
                prefix={<AlertOutlined />}
                valueStyle={{ color: kpis?.critical_alerts ? '#ff4d4f' : '#52c41a' }}
              />
              <Text type="secondary">
                {kpis?.unacknowledged_alerts || 0} unacknowledged
              </Text>
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic
                title="Compliance Score"
                value={kpis?.compliance_score || 0}
                suffix="%"
                prefix={<TeamOutlined />}
                valueStyle={{ color: (kpis?.compliance_score || 0) >= 80 ? '#52c41a' : '#faad14' }}
              />
              <Text type="secondary">Alerts ack'd within 30 min</Text>
            </Card>
          </Col>
        </Row>

        {/* Fluid Balance Summary */}
        <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
          <Col xs={24} md={8}>
            <Card size="small">
              <Statistic
                title="Total Fluid Input"
                value={kpis?.total_fluid_input_ml || 0}
                suffix="ml"
                valueStyle={{ color: '#1890ff' }}
              />
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card size="small">
              <Statistic
                title="Total Urine Output"
                value={kpis?.total_urine_output_ml || 0}
                suffix="ml"
                valueStyle={{ color: '#52c41a' }}
              />
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card size="small">
              <Statistic
                title="Net Balance"
                value={kpis?.net_balance_ml || 0}
                suffix="ml"
                valueStyle={{ color: (kpis?.net_balance_ml || 0) >= 0 ? '#52c41a' : '#ff4d4f' }}
              />
            </Card>
          </Col>
        </Row>

        <Tabs defaultActiveKey="overview">
          <TabPane tab="Overview" key="overview">
            <Row gutter={[16, 16]}>
              <Col xs={24} lg={16}>
                <Card title="Activity Trends" size="small">
                  {trendChartData.length > 0 ? (
                    <Line {...lineConfig} height={300} />
                  ) : (
                    <Text type="secondary">No trend data available</Text>
                  )}
                </Card>
              </Col>
              <Col xs={24} lg={8}>
                <Card title="Alerts by Severity" size="small">
                  {alertPieData.length > 0 ? (
                    <Pie {...pieConfig} height={300} />
                  ) : (
                    <Text type="secondary">No alert data available</Text>
                  )}
                </Card>
              </Col>
            </Row>
          </TabPane>

          <TabPane
            tab={
              <span>
                <WarningOutlined />
                Risk Patients
              </span>
            }
            key="risk"
          >
            <Card title="High-Risk Patients (AKI Risk Prediction)" size="small">
              <Table
                dataSource={riskPatients}
                columns={riskColumns}
                rowKey="patient_id"
                pagination={{ pageSize: 10 }}
                locale={{ emptyText: 'No high-risk patients identified' }}
              />
            </Card>
          </TabPane>

          <TabPane
            tab={
              <span>
                <TeamOutlined />
                Staff Performance
              </span>
            }
            key="staff"
          >
            <Row gutter={[16, 16]}>
              <Col xs={24} lg={12}>
                <Card title="Measurements by Staff" size="small">
                  {staffPerformance.length > 0 ? (
                    <Column {...staffChartConfig} height={300} />
                  ) : (
                    <Text type="secondary">Staff performance data not available</Text>
                  )}
                </Card>
              </Col>
              <Col xs={24} lg={12}>
                <Card title="Staff Activity Details" size="small">
                  <Table
                    dataSource={staffPerformance}
                    columns={staffColumns}
                    rowKey="user_id"
                    pagination={{ pageSize: 5 }}
                    size="small"
                  />
                </Card>
              </Col>
            </Row>
          </TabPane>
        </Tabs>
      </Spin>
    </div>
  );
};

export default Analytics;
