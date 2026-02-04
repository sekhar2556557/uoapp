import { useState } from 'react';
import {
  Card,
  Row,
  Col,
  Form,
  InputNumber,
  Select,
  Button,
  Typography,
  Alert,
  Steps,
  Space,
  Divider,
} from 'antd';
import {
  DownloadOutlined,
  PrinterOutlined,
  CheckCircleOutlined,
  AimOutlined,
} from '@ant-design/icons';
import { utilsService } from '../services';

const { Title, Text, Paragraph } = Typography;

const Calibration = () => {
  const [loading, setLoading] = useState(false);
  const [markerSize, setMarkerSize] = useState(5);
  const [dpi, setDpi] = useState(96);
  const [markerIds, setMarkerIds] = useState('0,1,2,3');

  const downloadMarkerPdf = async () => {
    setLoading(true);
    try {
      const blob = await utilsService.getArucoPdf(markerSize, dpi, markerIds);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `aruco_markers_${markerSize}cm.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to download PDF:', error);
    }
    setLoading(false);
  };

  const dpiPresets = [
    { label: 'Standard Screen (96 DPI)', value: 96 },
    { label: 'Retina Display (192 DPI)', value: 192 },
    { label: 'Standard Print (150 DPI)', value: 150 },
    { label: 'High Quality Print (300 DPI)', value: 300 },
  ];

  return (
    <div>
      <Title level={3}>ArUco Marker Calibration</Title>

      <Alert
        message="What are ArUco Markers?"
        description="ArUco markers are square fiducial markers used for camera calibration and accurate measurement. By placing a marker of known size next to your urine sample, the app can calculate the exact scale of the image and provide more accurate volume estimates."
        type="info"
        showIcon
        style={{ marginBottom: 24 }}
      />

      <Row gutter={24}>
        <Col xs={24} lg={12}>
          <Card title="Generate Printable Markers">
            <Form layout="vertical">
              <Form.Item label="Marker Size (cm)">
                <InputNumber
                  min={2}
                  max={10}
                  step={0.5}
                  value={markerSize}
                  onChange={(v) => setMarkerSize(v || 5)}
                  style={{ width: '100%' }}
                />
                <Text type="secondary">
                  Recommended: 5cm for most containers
                </Text>
              </Form.Item>

              <Form.Item label="DPI Preset">
                <Select value={dpi} onChange={setDpi}>
                  {dpiPresets.map((preset) => (
                    <Select.Option key={preset.value} value={preset.value}>
                      {preset.label}
                    </Select.Option>
                  ))}
                </Select>
                <Text type="secondary">
                  Match this to your printer or display settings
                </Text>
              </Form.Item>

              <Form.Item label="Marker IDs">
                <Select value={markerIds} onChange={setMarkerIds}>
                  <Select.Option value="0,1,2,3">0, 1, 2, 3 (Default)</Select.Option>
                  <Select.Option value="0,1">0, 1 (Minimal)</Select.Option>
                  <Select.Option value="0,1,2,3,4,5">0-5 (Extended)</Select.Option>
                </Select>
              </Form.Item>

              <Button
                type="primary"
                icon={<DownloadOutlined />}
                onClick={downloadMarkerPdf}
                loading={loading}
                size="large"
                block
              >
                Download PDF Markers
              </Button>
            </Form>
          </Card>

          <Card title="Screen Display Mode" style={{ marginTop: 16 }}>
            <Paragraph>
              If you have a second device (tablet or phone), you can display the marker
              on screen instead of printing. Make sure to:
            </Paragraph>
            <ul>
              <li>Set screen brightness to maximum</li>
              <li>Disable auto-brightness</li>
              <li>Use a clean screen</li>
              <li>Measure the displayed marker with a ruler to verify size</li>
            </ul>
            <Button
              icon={<PrinterOutlined />}
              onClick={() => window.open('/aruco-display.html', '_blank')}
              disabled
            >
              Open Screen Display (Coming Soon)
            </Button>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card title="How to Use ArUco Markers">
            <Steps
              direction="vertical"
              current={-1}
              items={[
                {
                  title: 'Print the Markers',
                  description: 'Download and print the PDF at 100% scale (no scaling). Verify the printed size with a ruler.',
                  icon: <PrinterOutlined />,
                },
                {
                  title: 'Position the Marker',
                  description: 'Place the marker on a flat surface next to the urine container. Ensure the marker is fully visible and not bent.',
                  icon: <AimOutlined />,
                },
                {
                  title: 'Take the Photo',
                  description: 'Capture the image with both the marker and urine sample clearly visible. Good lighting improves detection.',
                  icon: <AimOutlined />,
                },
                {
                  title: 'Automatic Calibration',
                  description: 'The app will detect the marker and use it to calculate accurate measurements.',
                  icon: <CheckCircleOutlined />,
                },
              ]}
            />
          </Card>

          <Card title="Marker Sizes Guide" style={{ marginTop: 16 }}>
            <Space direction="vertical" style={{ width: '100%' }}>
              <div>
                <Text strong>2-3 cm:</Text>
                <Text> Small specimen cups, test tubes</Text>
              </div>
              <div>
                <Text strong>5 cm:</Text>
                <Text> Standard measuring cups, urinals (Recommended)</Text>
              </div>
              <div>
                <Text strong>7-10 cm:</Text>
                <Text> Bedpans, large catheter bags</Text>
              </div>
            </Space>

            <Divider />

            <Alert
              message="Tip"
              description="Laminate your printed markers to protect them from moisture and make them reusable."
              type="success"
              showIcon
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default Calibration;
