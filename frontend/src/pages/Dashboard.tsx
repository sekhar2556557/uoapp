import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Row,
  Col,
  Card,
  Statistic,
  Typography,
  Tag,
  List,
  Button,
  Empty,
  Spin,
  Input,
  Space,
} from 'antd';
import {
  ExperimentOutlined,
  AlertOutlined,
  RiseOutlined,
  FallOutlined,
  PlusOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { Line } from '@ant-design/charts';
import { useAlertStore, useMeasurementStore } from '../store';
import { reportService } from '../services';
import type { FluidBalance, ClinicalAlert } from '../types';

const { Title, Text } = Typography;

const Dashboard = () => {
  const navigate = useNavigate();
  const [patientId, setPatientId] = useState('');
  const [fluidData, setFluidData] = useState<FluidBalance[]>([]);
  const [loading, setLoading] = useState(false);

  const { activeAlerts, stats, fetchActiveAlerts, fetchStats } = useAlertStore();
  const { measurements, fetchMeasurements } = useMeasurementStore();

  useEffect(() => {
    fetchActiveAlerts();
    fetchStats();
  }, [fetchActiveAlerts, fetchStats]);

  const loadPatientData = async () => {
    if (!patientId.trim()) return;
    setLoading(true);
    try {
      const [balances] = await Promise.all([
        reportService.getFluidBalance(patientId),
        fetchMeasurements({ patient_id: patientId, page_size: 5 }),
        fetchActiveAlerts(patientId),
        fetchStats(patientId),
      ]);
      setFluidData(balances);
    } catch (error) {
      console.error('Failed to load patient data:', error);
    }
    setLoading(false);
  };

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'red':
        return '#ff4d4f';
      case 'amber':
        return '#faad14';
      case 'green':
        return '#52c41a';
      default:
        return '#1890ff';
    }
  };

  const chartData = fluidData.flatMap((d) => [
    { date: d.date, value: Number(d.total_input_ml), type: 'Input' },
    { date: d.date, value: Number(d.total_output_ml), type: 'Output' },
    { date: d.date, value: Number(d.balance_ml), type: 'Balance' },
  ]);

  const chartConfig = {
    data: chartData,
    xField: 'date',
    yField: 'value',
    seriesField: 'type',
    color: ['#1890ff', '#52c41a', '#722ed1'],
    smooth: true,
    legend: { position: 'top' as const },
    yAxis: { title: { text: 'Volume (ml)' } },
    xAxis: { title: { text: 'Date' } },
  };

  const todayBalance = fluidData.length > 0 ? fluidData[fluidData.length - 1] : null;

  return (
    <div>
      <Row gutter={[16, 16]} align="middle" style={{ marginBottom: 24 }}>
        <Col flex="auto">
          <Title level={3} style={{ margin: 0 }}>Dashboard</Title>
        </Col>
        <Col>
          <Space>
            <Input
              placeholder="Enter Patient ID"
              value={patientId}
              onChange={(e) => setPatientId(e.target.value)}
              onPressEnter={loadPatientData}
              style={{ width: 200 }}
            />
            <Button type="primary" onClick={loadPatientData} loading={loading}>
              Load Data
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => navigate('/measurement')}
            >
              New Measurement
            </Button>
          </Space>
        </Col>
      </Row>

      {/* Alert Summary */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={12} md={6}>
          <Card className="dashboard-card">
            <Statistic
              title="Total Alerts"
              value={stats?.total_alerts || 0}
              prefix={<AlertOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card className="dashboard-card" style={{ borderLeft: '4px solid #ff4d4f' }}>
            <Statistic
              title="Red Alerts"
              value={stats?.red_count || 0}
              valueStyle={{ color: '#ff4d4f' }}
              prefix={<WarningOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card className="dashboard-card" style={{ borderLeft: '4px solid #faad14' }}>
            <Statistic
              title="Amber Alerts"
              value={stats?.amber_count || 0}
              valueStyle={{ color: '#faad14' }}
              prefix={<WarningOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card className="dashboard-card">
            <Statistic
              title="Unacknowledged"
              value={stats?.unacknowledged || 0}
              prefix={<AlertOutlined />}
            />
          </Card>
        </Col>
      </Row>

      {/* Today's Balance */}
      {todayBalance && (
        <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
          <Col xs={24} sm={8}>
            <Card className="dashboard-card">
              <Statistic
                title="Today's Input"
                value={Number(todayBalance.total_input_ml)}
                suffix="ml"
                prefix={<RiseOutlined style={{ color: '#1890ff' }} />}
                valueStyle={{ color: '#1890ff' }}
              />
            </Card>
          </Col>
          <Col xs={24} sm={8}>
            <Card className="dashboard-card">
              <Statistic
                title="Today's Output"
                value={Number(todayBalance.total_output_ml)}
                suffix="ml"
                prefix={<FallOutlined style={{ color: '#52c41a' }} />}
                valueStyle={{ color: '#52c41a' }}
              />
            </Card>
          </Col>
          <Col xs={24} sm={8}>
            <Card className="dashboard-card">
              <Statistic
                title="Net Balance"
                value={Number(todayBalance.balance_ml)}
                suffix="ml"
                prefix={<ExperimentOutlined style={{ color: '#722ed1' }} />}
                valueStyle={{
                  color: Number(todayBalance.balance_ml) < 0 ? '#ff4d4f' : '#722ed1',
                }}
              />
            </Card>
          </Col>
        </Row>
      )}

      <Row gutter={[16, 16]}>
        {/* Fluid Balance Chart */}
        <Col xs={24} lg={16}>
          <Card
            title="Fluid Balance Trend"
            className="dashboard-card"
            style={{ height: '100%' }}
          >
            {loading ? (
              <div style={{ textAlign: 'center', padding: 40 }}>
                <Spin />
              </div>
            ) : chartData.length > 0 ? (
              <Line {...chartConfig} height={300} />
            ) : (
              <Empty description="Enter a Patient ID to view fluid balance data" />
            )}
          </Card>
        </Col>

        {/* Active Alerts */}
        <Col xs={24} lg={8}>
          <Card
            title={
              <Space>
                <AlertOutlined />
                <span>Active Alerts</span>
                {activeAlerts.length > 0 && (
                  <Tag color="red">{activeAlerts.length}</Tag>
                )}
              </Space>
            }
            className="dashboard-card"
            extra={
              <Button type="link" onClick={() => navigate('/alerts')}>
                View All
              </Button>
            }
          >
            <List
              dataSource={activeAlerts.slice(0, 5)}
              renderItem={(alert: ClinicalAlert) => (
                <List.Item>
                  <List.Item.Meta
                    avatar={
                      <Tag color={getSeverityColor(alert.severity)}>
                        {alert.severity.toUpperCase()}
                      </Tag>
                    }
                    title={
                      <Text style={{ fontSize: 13 }}>
                        {alert.alert_type.replace(/_/g, ' ').toUpperCase()}
                      </Text>
                    }
                    description={
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {alert.message.length > 60
                          ? alert.message.substring(0, 60) + '...'
                          : alert.message}
                      </Text>
                    }
                  />
                </List.Item>
              )}
              locale={{ emptyText: 'No active alerts' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Recent Measurements */}
      <Row style={{ marginTop: 16 }}>
        <Col span={24}>
          <Card
            title="Recent Measurements"
            className="dashboard-card"
            extra={
              <Button type="link" onClick={() => navigate('/history')}>
                View All
              </Button>
            }
          >
            <List
              dataSource={measurements.slice(0, 5)}
              renderItem={(m) => (
                <List.Item>
                  <List.Item.Meta
                    title={
                      <Space>
                        <Tag color={m.measurement_type === 'urine_output' ? 'green' : 'blue'}>
                          {m.measurement_type.replace('_', ' ').toUpperCase()}
                        </Tag>
                        <Text strong>{m.volume_ml} ml</Text>
                      </Space>
                    }
                    description={
                      <Space>
                        <Text type="secondary">Patient: {m.patient_id}</Text>
                        {m.color_code && (
                          <Tag>{m.color_code.replace('_', ' ')}</Tag>
                        )}
                        <Text type="secondary">
                          {new Date(m.measured_at).toLocaleString()}
                        </Text>
                      </Space>
                    }
                  />
                </List.Item>
              )}
              locale={{ emptyText: 'No measurements yet' }}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default Dashboard;
