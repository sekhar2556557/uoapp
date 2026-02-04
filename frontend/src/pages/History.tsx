import { useEffect, useState } from 'react';
import {
  Card,
  Table,
  Tag,
  Button,
  Input,
  Select,
  DatePicker,
  Space,
  Typography,
  Popconfirm,
  message,
} from 'antd';
import { DeleteOutlined, SearchOutlined, ReloadOutlined } from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import dayjs from 'dayjs';
import { useMeasurementStore } from '../store';
import type { Measurement } from '../types';

const { Title } = Typography;
const { RangePicker } = DatePicker;

const History = () => {
  const [patientId, setPatientId] = useState('');
  const [measurementType, setMeasurementType] = useState<string | undefined>();
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs, dayjs.Dayjs] | null>(null);

  const {
    measurements,
    total,
    page,
    pageSize,
    isLoading,
    fetchMeasurements,
    deleteMeasurement,
  } = useMeasurementStore();

  useEffect(() => {
    loadData();
  }, []);

  const loadData = (pageNum = 1) => {
    fetchMeasurements({
      patient_id: patientId || undefined,
      measurement_type: measurementType,
      start_date: dateRange?.[0]?.format('YYYY-MM-DD'),
      end_date: dateRange?.[1]?.format('YYYY-MM-DD'),
      page: pageNum,
      page_size: pageSize,
    });
  };

  const handleSearch = () => {
    loadData(1);
  };

  const handleReset = () => {
    setPatientId('');
    setMeasurementType(undefined);
    setDateRange(null);
    fetchMeasurements({ page: 1, page_size: pageSize });
  };

  const handleDelete = async (id: string) => {
    await deleteMeasurement(id);
    message.success('Measurement deleted');
  };

  const getColorTag = (color: string | null) => {
    if (!color) return null;
    const colorMap: Record<string, string> = {
      pale_straw: '#f0f5e6',
      transparent_yellow: '#f5f5c6',
      dark_yellow: '#e6c35c',
      amber: '#d4a84b',
      orange: '#cc7a00',
      brown: '#8b4513',
    };
    return (
      <Tag
        style={{
          backgroundColor: colorMap[color] || '#f0f0f0',
          color: ['amber', 'orange', 'brown'].includes(color) ? '#fff' : '#333',
        }}
      >
        {color.replace('_', ' ')}
      </Tag>
    );
  };

  const columns: ColumnsType<Measurement> = [
    {
      title: 'Date/Time',
      dataIndex: 'measured_at',
      key: 'measured_at',
      render: (date: string) => dayjs(date).format('YYYY-MM-DD HH:mm'),
      sorter: (a, b) => dayjs(a.measured_at).unix() - dayjs(b.measured_at).unix(),
    },
    {
      title: 'Patient ID',
      dataIndex: 'patient_id',
      key: 'patient_id',
    },
    {
      title: 'Type',
      dataIndex: 'measurement_type',
      key: 'measurement_type',
      render: (type: string) => (
        <Tag color={type === 'urine_output' ? 'green' : 'blue'}>
          {type.replace('_', ' ').toUpperCase()}
        </Tag>
      ),
    },
    {
      title: 'Volume (ml)',
      dataIndex: 'volume_ml',
      key: 'volume_ml',
      render: (vol: number) => <strong>{vol}</strong>,
      sorter: (a, b) => Number(a.volume_ml) - Number(b.volume_ml),
    },
    {
      title: 'Color',
      dataIndex: 'color_code',
      key: 'color_code',
      render: getColorTag,
    },
    {
      title: 'Container',
      dataIndex: 'container_type',
      key: 'container_type',
      render: (type: string | null) =>
        type ? type.replace('_', ' ') : '-',
    },
    {
      title: 'Calibrated',
      dataIndex: 'aruco_calibrated',
      key: 'aruco_calibrated',
      render: (calibrated: boolean) => (
        <Tag color={calibrated ? 'green' : 'default'}>
          {calibrated ? 'Yes' : 'No'}
        </Tag>
      ),
    },
    {
      title: 'Confidence',
      dataIndex: 'confidence_score',
      key: 'confidence_score',
      render: (score: number | null) =>
        score ? `${score}%` : '-',
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_, record) => (
        <Popconfirm
          title="Delete this measurement?"
          onConfirm={() => handleDelete(record.id)}
          okText="Yes"
          cancelText="No"
        >
          <Button type="text" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      ),
    },
  ];

  return (
    <div>
      <Title level={3}>Measurement History</Title>

      <Card style={{ marginBottom: 16 }}>
        <Space wrap>
          <Input
            placeholder="Patient ID"
            value={patientId}
            onChange={(e) => setPatientId(e.target.value)}
            style={{ width: 150 }}
            allowClear
          />
          <Select
            placeholder="Measurement Type"
            value={measurementType}
            onChange={setMeasurementType}
            style={{ width: 160 }}
            allowClear
          >
            <Select.Option value="urine_output">Urine Output</Select.Option>
            <Select.Option value="fluid_input">Fluid Input</Select.Option>
          </Select>
          <RangePicker
            value={dateRange}
            onChange={(dates) => setDateRange(dates as [dayjs.Dayjs, dayjs.Dayjs] | null)}
          />
          <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
            Search
          </Button>
          <Button icon={<ReloadOutlined />} onClick={handleReset}>
            Reset
          </Button>
        </Space>
      </Card>

      <Card>
        <Table
          columns={columns}
          dataSource={measurements}
          rowKey="id"
          loading={isLoading}
          pagination={{
            current: page,
            pageSize: pageSize,
            total: total,
            showSizeChanger: true,
            showTotal: (total) => `Total ${total} records`,
            onChange: (page) => loadData(page),
          }}
          scroll={{ x: 1200 }}
        />
      </Card>
    </div>
  );
};

export default History;
