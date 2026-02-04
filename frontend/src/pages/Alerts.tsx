import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Tag,
  Button,
  Select,
  Space,
  Typography,
  Modal,
  Descriptions,
  message,
} from 'antd';
import {
  CheckOutlined,
  EyeOutlined,
  ReloadOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import dayjs from 'dayjs';
import { useAlertStore } from '../store';
import type { ClinicalAlert } from '../types';

const { Title, Text, Paragraph } = Typography;

const Alerts = () => {
  const [selectedAlert, setSelectedAlert] = useState<ClinicalAlert | null>(null);
  const [modalVisible, setModalVisible] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<string | undefined>();
  const [acknowledgedFilter, setAcknowledgedFilter] = useState<boolean | undefined>();

  const {
    alerts,
    total,
    page,
    isLoading,
    fetchAlerts,
    acknowledgeAlert,
    fetchStats,
  } = useAlertStore();

  useEffect(() => {
    loadData();
    fetchStats();
  }, []);

  const loadData = (pageNum = 1) => {
    fetchAlerts({
      severity: severityFilter,
      acknowledged: acknowledgedFilter,
      page: pageNum,
    });
  };

  const handleAcknowledge = async (id: string) => {
    await acknowledgeAlert(id);
    message.success('Alert acknowledged');
  };

  const handleViewDetails = (alert: ClinicalAlert) => {
    setSelectedAlert(alert);
    setModalVisible(true);
  };

  const getSeverityTag = (severity: string) => {
    const config = {
      red: { color: '#ff4d4f', text: 'RED - URGENT' },
      amber: { color: '#faad14', text: 'AMBER - WARNING' },
      green: { color: '#52c41a', text: 'GREEN - INFO' },
    };
    const { color, text } = config[severity as keyof typeof config] || { color: '#1890ff', text: severity };
    return <Tag color={color}>{text}</Tag>;
  };

  const columns: ColumnsType<ClinicalAlert> = [
    {
      title: 'Time',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => dayjs(date).format('YYYY-MM-DD HH:mm'),
      sorter: (a, b) => dayjs(a.created_at).unix() - dayjs(b.created_at).unix(),
      defaultSortOrder: 'descend',
    },
    {
      title: 'Patient',
      dataIndex: 'patient_id',
      key: 'patient_id',
    },
    {
      title: 'Severity',
      dataIndex: 'severity',
      key: 'severity',
      render: getSeverityTag,
      filters: [
        { text: 'Red', value: 'red' },
        { text: 'Amber', value: 'amber' },
        { text: 'Green', value: 'green' },
      ],
    },
    {
      title: 'Type',
      dataIndex: 'alert_type',
      key: 'alert_type',
      render: (type: string) => (
        <Tag>{type.replace(/_/g, ' ').toUpperCase()}</Tag>
      ),
    },
    {
      title: 'Message',
      dataIndex: 'message',
      key: 'message',
      ellipsis: true,
      render: (msg: string) => (
        <Text style={{ maxWidth: 300 }} ellipsis={{ tooltip: msg }}>
          {msg}
        </Text>
      ),
    },
    {
      title: 'Status',
      dataIndex: 'acknowledged',
      key: 'acknowledged',
      render: (ack: boolean, record) => (
        ack ? (
          <Tag color="default">
            Acknowledged
            <br />
            <Text type="secondary" style={{ fontSize: 11 }}>
              {record.acknowledged_at && dayjs(record.acknowledged_at).format('MM/DD HH:mm')}
            </Text>
          </Tag>
        ) : (
          <Tag color="warning" icon={<ExclamationCircleOutlined />}>
            Active
          </Tag>
        )
      ),
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_, record) => (
        <Space>
          <Button
            type="text"
            icon={<EyeOutlined />}
            onClick={() => handleViewDetails(record)}
          />
          {!record.acknowledged && (
            <Button
              type="primary"
              size="small"
              icon={<CheckOutlined />}
              onClick={() => handleAcknowledge(record.id)}
            >
              Acknowledge
            </Button>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Title level={3}>Clinical Alerts</Title>

      <Card style={{ marginBottom: 16 }}>
        <Space wrap>
          <Select
            placeholder="Filter by Severity"
            value={severityFilter}
            onChange={(v) => {
              setSeverityFilter(v);
              fetchAlerts({ severity: v, acknowledged: acknowledgedFilter });
            }}
            style={{ width: 150 }}
            allowClear
          >
            <Select.Option value="red">Red - Urgent</Select.Option>
            <Select.Option value="amber">Amber - Warning</Select.Option>
            <Select.Option value="green">Green - Info</Select.Option>
          </Select>
          <Select
            placeholder="Filter by Status"
            value={acknowledgedFilter}
            onChange={(v) => {
              setAcknowledgedFilter(v);
              fetchAlerts({ severity: severityFilter, acknowledged: v });
            }}
            style={{ width: 150 }}
            allowClear
          >
            <Select.Option value={false}>Active</Select.Option>
            <Select.Option value={true}>Acknowledged</Select.Option>
          </Select>
          <Button icon={<ReloadOutlined />} onClick={() => loadData()}>
            Refresh
          </Button>
        </Space>
      </Card>

      <Card>
        <Table
          columns={columns}
          dataSource={alerts}
          rowKey="id"
          loading={isLoading}
          pagination={{
            current: page,
            pageSize: 20,
            total: total,
            showTotal: (total) => `Total ${total} alerts`,
            onChange: (page) => loadData(page),
          }}
          rowClassName={(record) =>
            !record.acknowledged
              ? record.severity === 'red'
                ? 'alert-red'
                : record.severity === 'amber'
                ? 'alert-amber'
                : ''
              : ''
          }
        />
      </Card>

      <Modal
        title="Alert Details"
        open={modalVisible}
        onCancel={() => setModalVisible(false)}
        footer={[
          <Button key="close" onClick={() => setModalVisible(false)}>
            Close
          </Button>,
          selectedAlert && !selectedAlert.acknowledged && (
            <Button
              key="acknowledge"
              type="primary"
              onClick={() => {
                handleAcknowledge(selectedAlert.id);
                setModalVisible(false);
              }}
            >
              Acknowledge
            </Button>
          ),
        ]}
        width={600}
      >
        {selectedAlert && (
          <Descriptions column={1} bordered>
            <Descriptions.Item label="Patient ID">
              {selectedAlert.patient_id}
            </Descriptions.Item>
            <Descriptions.Item label="Severity">
              {getSeverityTag(selectedAlert.severity)}
            </Descriptions.Item>
            <Descriptions.Item label="Alert Type">
              {selectedAlert.alert_type.replace(/_/g, ' ').toUpperCase()}
            </Descriptions.Item>
            <Descriptions.Item label="Created">
              {dayjs(selectedAlert.created_at).format('YYYY-MM-DD HH:mm:ss')}
            </Descriptions.Item>
            <Descriptions.Item label="Status">
              {selectedAlert.acknowledged ? (
                <Tag color="default">Acknowledged</Tag>
              ) : (
                <Tag color="warning">Active</Tag>
              )}
            </Descriptions.Item>
            {selectedAlert.acknowledged_at && (
              <Descriptions.Item label="Acknowledged At">
                {dayjs(selectedAlert.acknowledged_at).format('YYYY-MM-DD HH:mm:ss')}
              </Descriptions.Item>
            )}
            <Descriptions.Item label="Message">
              <Paragraph>{selectedAlert.message}</Paragraph>
            </Descriptions.Item>
            {selectedAlert.recommendation && (
              <Descriptions.Item label="Recommendation">
                <Paragraph style={{ color: '#1890ff' }}>
                  {selectedAlert.recommendation}
                </Paragraph>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Modal>
    </div>
  );
};

export default Alerts;
