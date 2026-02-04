import { useState } from 'react';
import {
  Card,
  Row,
  Col,
  Form,
  Input,
  DatePicker,
  Button,
  Typography,
  Divider,
  InputNumber,
  Checkbox,
  Space,
  message,
  Alert,
  Statistic,
} from 'antd';
import {
  FilePdfOutlined,
  CalculatorOutlined,
} from '@ant-design/icons';
import { Line, Pie } from '@ant-design/charts';
import dayjs from 'dayjs';
import { reportService, utilsService } from '../services';
import type { FluidBalance, CreatinineResult } from '../types';

const { Title, Text } = Typography;
const { RangePicker } = DatePicker;

const Reports = () => {
  const [loading, setLoading] = useState(false);
  const [fluidData, setFluidData] = useState<FluidBalance[]>([]);
  const [colorData, setColorData] = useState<{ labels: string[]; data: number[]; colors: string[] } | null>(null);
  const [creatinineResult, setCreatinineResult] = useState<CreatinineResult | null>(null);

  const [patientId, setPatientId] = useState('');
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs, dayjs.Dayjs] | null>(null);
  
  const [creatinineForm] = Form.useForm();

  const loadReportData = async () => {
    if (!patientId) {
      message.warning('Please enter a Patient ID');
      return;
    }
    setLoading(true);
    try {
      const [balances, colors] = await Promise.all([
        reportService.getFluidBalance(
          patientId,
          dateRange?.[0]?.format('YYYY-MM-DD'),
          dateRange?.[1]?.format('YYYY-MM-DD')
        ),
        reportService.getColorDistribution(patientId, 7),
      ]);
      setFluidData(balances);
      setColorData(colors);
    } catch (error) {
      message.error('Failed to load report data');
    }
    setLoading(false);
  };

  const downloadPdf = async () => {
    if (!patientId) {
      message.warning('Please enter a Patient ID');
      return;
    }
    setLoading(true);
    try {
      const blob = await reportService.generatePdf(
        patientId,
        dateRange?.[0]?.format('YYYY-MM-DD'),
        dateRange?.[1]?.format('YYYY-MM-DD')
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `clinical_report_${patientId}_${dayjs().format('YYYY-MM-DD')}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      message.success('PDF downloaded successfully');
    } catch (error) {
      message.error('Failed to generate PDF');
    }
    setLoading(false);
  };

  const calculateCreatinine = async (values: {
    age: number;
    weight_kg: number;
    serum_creatinine: number;
    is_female: boolean;
    is_african_american: boolean;
  }) => {
    try {
      const result = await utilsService.calculateCreatinine(values);
      setCreatinineResult(result);
    } catch (error) {
      message.error('Calculation failed');
    }
  };

  const chartData = fluidData.flatMap((d) => [
    { date: d.date, value: Number(d.total_input_ml), type: 'Input' },
    { date: d.date, value: Number(d.total_output_ml), type: 'Output' },
    { date: d.date, value: Number(d.balance_ml), type: 'Balance' },
  ]);

  const lineConfig = {
    data: chartData,
    xField: 'date',
    yField: 'value',
    seriesField: 'type',
    color: ['#1890ff', '#52c41a', '#722ed1'],
    smooth: true,
    legend: { position: 'top' as const },
  };

  const pieData = colorData
    ? colorData.labels.map((label, idx) => ({
        type: label,
        value: colorData.data[idx],
      }))
    : [];

  const pieConfig = {
    data: pieData,
    angleField: 'value',
    colorField: 'type',
    color: colorData?.colors || [],
    radius: 0.8,
    label: {
      type: 'outer',
      content: '{name} ({percentage})',
    },
  };

  const getStageColor = (stage: string) => {
    if (stage === 'G1' || stage === 'G2') return '#52c41a';
    if (stage === 'G3a' || stage === 'G3b') return '#faad14';
    return '#ff4d4f';
  };

  return (
    <div>
      <Title level={3}>Reports & Analysis</Title>

      {/* Report Generation */}
      <Card title="Generate Clinical Report" style={{ marginBottom: 16 }}>
        <Space wrap style={{ marginBottom: 16 }}>
          <Input
            placeholder="Patient ID"
            value={patientId}
            onChange={(e) => setPatientId(e.target.value)}
            style={{ width: 150 }}
          />
          <RangePicker
            value={dateRange}
            onChange={(dates) => setDateRange(dates as [dayjs.Dayjs, dayjs.Dayjs] | null)}
          />
          <Button type="primary" onClick={loadReportData} loading={loading}>
            Load Data
          </Button>
          <Button
            type="primary"
            icon={<FilePdfOutlined />}
            onClick={downloadPdf}
            loading={loading}
          >
            Download PDF Report
          </Button>
        </Space>

        {fluidData.length > 0 && (
          <Row gutter={[16, 16]}>
            <Col xs={24} lg={16}>
              <Card title="Fluid Balance Trend" size="small">
                <Line {...lineConfig} height={300} />
              </Card>
            </Col>
            <Col xs={24} lg={8}>
              <Card title="Urine Color Distribution (7 days)" size="small">
                {pieData.length > 0 ? (
                  <Pie {...pieConfig} height={300} />
                ) : (
                  <Text type="secondary">No color data available</Text>
                )}
              </Card>
            </Col>
          </Row>
        )}
      </Card>

      {/* Creatinine Calculator */}
      <Card
        title={
          <Space>
            <CalculatorOutlined />
            <span>Creatinine Clearance Calculator (CKD-EPI 2021)</span>
          </Space>
        }
      >
        <Row gutter={24}>
          <Col xs={24} md={12}>
            <Form
              form={creatinineForm}
              layout="vertical"
              onFinish={calculateCreatinine}
              initialValues={{
                is_female: false,
                is_african_american: false,
              }}
            >
              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item
                    name="age"
                    label="Age (years)"
                    rules={[{ required: true }]}
                  >
                    <InputNumber min={18} max={120} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item
                    name="weight_kg"
                    label="Weight (kg)"
                    rules={[{ required: true }]}
                  >
                    <InputNumber min={30} max={300} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
              </Row>

              <Form.Item
                name="serum_creatinine"
                label="Serum Creatinine (mg/dL)"
                rules={[{ required: true }]}
              >
                <InputNumber min={0.1} max={30} step={0.1} style={{ width: '100%' }} />
              </Form.Item>

              <Form.Item name="is_female" valuePropName="checked">
                <Checkbox>Female</Checkbox>
              </Form.Item>

              <Button type="primary" htmlType="submit" icon={<CalculatorOutlined />}>
                Calculate eGFR
              </Button>
            </Form>
          </Col>

          <Col xs={24} md={12}>
            {creatinineResult && (
              <Card>
                <Row gutter={16}>
                  <Col span={12}>
                    <Statistic
                      title="eGFR"
                      value={creatinineResult.egfr}
                      suffix="ml/min/1.73m²"
                      valueStyle={{ color: getStageColor(creatinineResult.egfr_stage) }}
                    />
                  </Col>
                  <Col span={12}>
                    <Statistic
                      title="CKD Stage"
                      value={creatinineResult.egfr_stage}
                      valueStyle={{ color: getStageColor(creatinineResult.egfr_stage) }}
                    />
                  </Col>
                </Row>

                <Divider />

                <Text strong>Interpretation:</Text>
                <p>{creatinineResult.interpretation}</p>

                <Divider />

                <Text strong>Recommendations:</Text>
                {creatinineResult.recommendations.map((rec, idx) => (
                  <Alert
                    key={idx}
                    message={rec}
                    type={
                      rec.includes('CRITICAL') || rec.includes('Urgent')
                        ? 'error'
                        : rec.includes('referral') || rec.includes('Monitor')
                        ? 'warning'
                        : 'info'
                    }
                    style={{ marginTop: 8 }}
                    showIcon
                  />
                ))}
              </Card>
            )}
          </Col>
        </Row>
      </Card>
    </div>
  );
};

export default Reports;
