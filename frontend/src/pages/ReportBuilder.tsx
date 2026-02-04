import { useState, useEffect } from 'react';
import {
  Card,
  Row,
  Col,
  Button,
  Typography,
  Table,
  Tag,
  Space,
  Modal,
  Form,
  Input,
  Select,
  Tabs,
  message,
  Spin,
  Empty,
  Popconfirm,
  List,
  Badge,
  Tooltip,
  Divider,
} from 'antd';
import {
  PlusOutlined,
  PlayCircleOutlined,
  ClockCircleOutlined,
  DownloadOutlined,
  DeleteOutlined,
  EditOutlined,
  FileTextOutlined,
  ScheduleOutlined,
  CopyOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { reportBuilderService } from '../services';

const { Title, Text } = Typography;
const { TabPane } = Tabs;
const { TextArea } = Input;

interface Template {
  id: string;
  name: string;
  description: string;
  template_type: string;
  is_public: boolean;
  is_system: boolean;
  created_at: string;
  updated_at: string;
}

interface ScheduledReport {
  id: string;
  name: string;
  template_id: string;
  schedule_cron: string;
  recipients: string[];
  export_format: string;
  is_active: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
}

interface ReportRun {
  id: string;
  template_id: string;
  status: string;
  file_format: string;
  file_size: string;
  row_count: string;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

interface Preset {
  name: string;
  type: string;
  description: string;
  config: Record<string, unknown>;
}

const ReportBuilder = () => {
  const [loading, setLoading] = useState(false);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [scheduledReports, setScheduledReports] = useState<ScheduledReport[]>([]);
  const [reportRuns, setReportRuns] = useState<ReportRun[]>([]);
  const [presets, setPresets] = useState<Preset[]>([]);
  
  const [templateModal, setTemplateModal] = useState(false);
  const [scheduleModal, setScheduleModal] = useState(false);
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null);
  const [runningReport, setRunningReport] = useState<string | null>(null);
  
  const [templateForm] = Form.useForm();
  const [scheduleForm] = Form.useForm();

  const loadData = async () => {
    setLoading(true);
    try {
      const [templatesData, scheduledData, runsData, presetsData] = await Promise.all([
        reportBuilderService.listTemplates(),
        reportBuilderService.listScheduledReports(),
        reportBuilderService.listReportRuns({ limit: 20 }),
        reportBuilderService.getPresets(),
      ]);
      setTemplates(templatesData);
      setScheduledReports(scheduledData);
      setReportRuns(runsData);
      setPresets(presetsData.presets || []);
    } catch (error) {
      message.error('Failed to load report data');
    }
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateTemplate = async (values: {
    name: string;
    description: string;
    template_type: string;
    is_public: boolean;
  }) => {
    try {
      await reportBuilderService.createTemplate({
        ...values,
        template_config: {
          columns: [],
          filters: [],
          groupings: [],
          sorting: [],
          charts: [],
          aggregations: [],
        },
      });
      message.success('Template created');
      setTemplateModal(false);
      templateForm.resetFields();
      loadData();
    } catch (error) {
      message.error('Failed to create template');
    }
  };

  const handleCreateFromPreset = async (preset: Preset) => {
    try {
      await reportBuilderService.createTemplate({
        name: preset.name,
        description: preset.description,
        template_type: preset.type,
        template_config: preset.config,
        is_public: false,
      });
      message.success('Template created from preset');
      loadData();
    } catch (error) {
      message.error('Failed to create template');
    }
  };

  const handleRunReport = async (templateId: string, format: string = 'pdf') => {
    setRunningReport(templateId);
    try {
      const run = await reportBuilderService.runTemplate(templateId, {
        parameters: {},
        export_format: format,
      });
      message.success('Report generation started');
      
      // Poll for completion
      const checkStatus = async () => {
        const status = await reportBuilderService.getReportRun(run.id);
        if (status.status === 'completed') {
          message.success('Report ready for download');
          loadData();
          setRunningReport(null);
        } else if (status.status === 'failed') {
          message.error(`Report failed: ${status.error_message}`);
          setRunningReport(null);
        } else {
          setTimeout(checkStatus, 2000);
        }
      };
      setTimeout(checkStatus, 2000);
    } catch (error) {
      message.error('Failed to run report');
      setRunningReport(null);
    }
  };

  const handleDownloadRun = async (runId: string, format: string) => {
    try {
      const blob = await reportBuilderService.downloadReport(runId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const ext = format === 'excel' ? 'xlsx' : format === 'pdf' ? 'pdf' : 'csv';
      a.download = `report_${dayjs().format('YYYY-MM-DD_HHmmss')}.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
      message.success('Report downloaded');
    } catch (error) {
      message.error('Download failed');
    }
  };

  const handleDeleteTemplate = async (templateId: string) => {
    try {
      await reportBuilderService.deleteTemplate(templateId);
      message.success('Template deleted');
      loadData();
    } catch (error) {
      message.error('Failed to delete template');
    }
  };

  const handleCreateSchedule = async (values: {
    name: string;
    schedule_cron: string;
    recipients: string;
    export_format: string;
  }) => {
    if (!selectedTemplate) return;
    
    try {
      await reportBuilderService.createScheduledReport({
        template_id: selectedTemplate.id,
        name: values.name,
        schedule_cron: values.schedule_cron,
        recipients: values.recipients ? values.recipients.split(',').map(e => e.trim()) : [],
        export_format: values.export_format,
      });
      message.success('Scheduled report created');
      setScheduleModal(false);
      scheduleForm.resetFields();
      setSelectedTemplate(null);
      loadData();
    } catch (error) {
      message.error('Failed to create schedule');
    }
  };

  const handleToggleSchedule = async (scheduleId: string, isActive: boolean) => {
    try {
      await reportBuilderService.updateScheduledReport(scheduleId, { is_active: !isActive });
      message.success(isActive ? 'Schedule paused' : 'Schedule activated');
      loadData();
    } catch (error) {
      message.error('Failed to update schedule');
    }
  };

  const handleDeleteSchedule = async (scheduleId: string) => {
    try {
      await reportBuilderService.deleteScheduledReport(scheduleId);
      message.success('Schedule deleted');
      loadData();
    } catch (error) {
      message.error('Failed to delete schedule');
    }
  };

  const templateColumns = [
    {
      title: 'Name',
      dataIndex: 'name',
      key: 'name',
      render: (name: string, record: Template) => (
        <Space>
          <FileTextOutlined />
          <Text strong>{name}</Text>
          {record.is_system && <Tag color="blue">System</Tag>}
          {record.is_public && <Tag color="green">Public</Tag>}
        </Space>
      ),
    },
    {
      title: 'Type',
      dataIndex: 'template_type',
      key: 'template_type',
      render: (type: string) => <Tag>{type}</Tag>,
    },
    {
      title: 'Updated',
      dataIndex: 'updated_at',
      key: 'updated_at',
      render: (date: string) => dayjs(date).format('MMM D, YYYY'),
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: unknown, record: Template) => (
        <Space>
          <Tooltip title="Run as PDF">
            <Button
              type="primary"
              size="small"
              icon={<PlayCircleOutlined />}
              onClick={() => handleRunReport(record.id, 'pdf')}
              loading={runningReport === record.id}
            >
              Run
            </Button>
          </Tooltip>
          <Tooltip title="Run as Excel">
            <Button
              size="small"
              icon={<DownloadOutlined />}
              onClick={() => handleRunReport(record.id, 'excel')}
              loading={runningReport === record.id}
            />
          </Tooltip>
          <Tooltip title="Schedule">
            <Button
              size="small"
              icon={<ClockCircleOutlined />}
              onClick={() => {
                setSelectedTemplate(record);
                setScheduleModal(true);
              }}
            />
          </Tooltip>
          {!record.is_system && (
            <Popconfirm
              title="Delete this template?"
              onConfirm={() => handleDeleteTemplate(record.id)}
            >
              <Button size="small" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  const scheduledColumns = [
    {
      title: 'Name',
      dataIndex: 'name',
      key: 'name',
      render: (name: string, record: ScheduledReport) => (
        <Space>
          <ScheduleOutlined />
          <Text>{name}</Text>
          <Badge status={record.is_active ? 'success' : 'default'} />
        </Space>
      ),
    },
    {
      title: 'Schedule',
      dataIndex: 'schedule_cron',
      key: 'schedule_cron',
      render: (cron: string) => <Tag color="blue">{cron}</Tag>,
    },
    {
      title: 'Format',
      dataIndex: 'export_format',
      key: 'export_format',
      render: (format: string) => <Tag>{format.toUpperCase()}</Tag>,
    },
    {
      title: 'Next Run',
      dataIndex: 'next_run_at',
      key: 'next_run_at',
      render: (date: string | null) => date ? dayjs(date).format('MMM D, HH:mm') : '-',
    },
    {
      title: 'Last Run',
      dataIndex: 'last_run_at',
      key: 'last_run_at',
      render: (date: string | null) => date ? dayjs(date).format('MMM D, HH:mm') : 'Never',
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: unknown, record: ScheduledReport) => (
        <Space>
          <Button
            size="small"
            onClick={() => handleToggleSchedule(record.id, record.is_active)}
          >
            {record.is_active ? 'Pause' : 'Activate'}
          </Button>
          <Popconfirm
            title="Delete this schedule?"
            onConfirm={() => handleDeleteSchedule(record.id)}
          >
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const runColumns = [
    {
      title: 'ID',
      dataIndex: 'id',
      key: 'id',
      render: (id: string) => <Text code>{id.slice(0, 8)}</Text>,
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => {
        const colors: Record<string, string> = {
          completed: 'green',
          processing: 'blue',
          pending: 'gold',
          failed: 'red',
        };
        return <Tag color={colors[status]}>{status.toUpperCase()}</Tag>;
      },
    },
    {
      title: 'Format',
      dataIndex: 'file_format',
      key: 'file_format',
      render: (format: string) => format ? <Tag>{format.toUpperCase()}</Tag> : '-',
    },
    {
      title: 'Size',
      dataIndex: 'file_size',
      key: 'file_size',
      render: (size: string) => size || '-',
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => dayjs(date).format('MMM D, HH:mm'),
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: unknown, record: ReportRun) => (
        <Space>
          {record.status === 'completed' && (
            <Button
              size="small"
              type="primary"
              icon={<DownloadOutlined />}
              onClick={() => handleDownloadRun(record.id, record.file_format)}
            >
              Download
            </Button>
          )}
          {record.status === 'failed' && record.error_message && (
            <Tooltip title={record.error_message}>
              <Tag color="red">Error</Tag>
            </Tooltip>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={3}>
            <FileTextOutlined /> Report Builder
          </Title>
        </Col>
        <Col>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={loadData} loading={loading}>
              Refresh
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setTemplateModal(true)}>
              New Template
            </Button>
          </Space>
        </Col>
      </Row>

      <Spin spinning={loading}>
        <Tabs defaultActiveKey="templates">
          <TabPane tab="Templates" key="templates">
            <Row gutter={[16, 16]}>
              <Col span={24}>
                <Card title="Report Templates" size="small">
                  <Table
                    dataSource={templates}
                    columns={templateColumns}
                    rowKey="id"
                    pagination={{ pageSize: 10 }}
                    locale={{ emptyText: 'No templates yet. Create one or use a preset.' }}
                  />
                </Card>
              </Col>
            </Row>

            <Divider>Quick Start Presets</Divider>

            <Row gutter={[16, 16]}>
              {presets.map((preset, idx) => (
                <Col xs={24} sm={12} md={6} key={idx}>
                  <Card
                    hoverable
                    size="small"
                    title={preset.name}
                    extra={<Tag>{preset.type}</Tag>}
                    actions={[
                      <Button
                        key="create"
                        type="link"
                        icon={<CopyOutlined />}
                        onClick={() => handleCreateFromPreset(preset)}
                      >
                        Use Preset
                      </Button>,
                    ]}
                  >
                    <Text type="secondary">{preset.description}</Text>
                  </Card>
                </Col>
              ))}
            </Row>
          </TabPane>

          <TabPane tab="Scheduled Reports" key="scheduled">
            <Card title="Scheduled Reports" size="small">
              <Table
                dataSource={scheduledReports}
                columns={scheduledColumns}
                rowKey="id"
                pagination={{ pageSize: 10 }}
                locale={{ emptyText: 'No scheduled reports. Schedule a template to automate delivery.' }}
              />
            </Card>
          </TabPane>

          <TabPane tab="Report History" key="history">
            <Card title="Recent Report Runs" size="small">
              <Table
                dataSource={reportRuns}
                columns={runColumns}
                rowKey="id"
                pagination={{ pageSize: 10 }}
                locale={{ emptyText: 'No reports generated yet.' }}
              />
            </Card>
          </TabPane>
        </Tabs>
      </Spin>

      {/* Create Template Modal */}
      <Modal
        title="Create Report Template"
        open={templateModal}
        onCancel={() => {
          setTemplateModal(false);
          templateForm.resetFields();
        }}
        onOk={() => templateForm.submit()}
      >
        <Form
          form={templateForm}
          layout="vertical"
          onFinish={handleCreateTemplate}
          initialValues={{ template_type: 'custom', is_public: false }}
        >
          <Form.Item
            name="name"
            label="Template Name"
            rules={[{ required: true, message: 'Name is required' }]}
          >
            <Input placeholder="e.g., Weekly Patient Summary" />
          </Form.Item>
          <Form.Item name="description" label="Description">
            <TextArea rows={2} placeholder="Brief description of this report" />
          </Form.Item>
          <Form.Item name="template_type" label="Type">
            <Select>
              <Select.Option value="custom">Custom</Select.Option>
              <Select.Option value="patient">Patient Report</Select.Option>
              <Select.Option value="organization">Organization Report</Select.Option>
              <Select.Option value="compliance">Compliance Report</Select.Option>
            </Select>
          </Form.Item>
          <Form.Item name="is_public" valuePropName="checked">
            <Select>
              <Select.Option value={false}>Private (only you)</Select.Option>
              <Select.Option value={true}>Public (all users)</Select.Option>
            </Select>
          </Form.Item>
        </Form>
      </Modal>

      {/* Schedule Report Modal */}
      <Modal
        title={`Schedule: ${selectedTemplate?.name || 'Report'}`}
        open={scheduleModal}
        onCancel={() => {
          setScheduleModal(false);
          scheduleForm.resetFields();
          setSelectedTemplate(null);
        }}
        onOk={() => scheduleForm.submit()}
      >
        <Form
          form={scheduleForm}
          layout="vertical"
          onFinish={handleCreateSchedule}
          initialValues={{ export_format: 'pdf' }}
        >
          <Form.Item
            name="name"
            label="Schedule Name"
            rules={[{ required: true }]}
          >
            <Input placeholder="e.g., Weekly Monday Report" />
          </Form.Item>
          <Form.Item
            name="schedule_cron"
            label="Schedule (Cron Expression)"
            rules={[{ required: true }]}
            extra="Examples: '0 9 * * 1' (Mon 9AM), '0 0 1 * *' (1st of month)"
          >
            <Input placeholder="0 9 * * 1" />
          </Form.Item>
          <Form.Item
            name="recipients"
            label="Email Recipients (comma-separated)"
          >
            <Input placeholder="user1@example.com, user2@example.com" />
          </Form.Item>
          <Form.Item name="export_format" label="Format">
            <Select>
              <Select.Option value="pdf">PDF</Select.Option>
              <Select.Option value="excel">Excel</Select.Option>
              <Select.Option value="csv">CSV</Select.Option>
            </Select>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default ReportBuilder;
