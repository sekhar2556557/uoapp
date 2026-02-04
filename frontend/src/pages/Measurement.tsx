import { useState, useRef, useCallback, useEffect } from 'react';
import {
  Card,
  Row,
  Col,
  Button,
  Form,
  Input,
  Select,
  InputNumber,
  Upload,
  message,
  Typography,
  Alert,
  Divider,
  Tag,
  Space,
  Steps,
  Result,
} from 'antd';
import {
  CameraOutlined,
  UploadOutlined,
  SaveOutlined,
  ReloadOutlined,
  CheckCircleOutlined,
} from '@ant-design/icons';
import { useMeasurementStore } from '../store';
import { utilsService } from '../services';
import type { ContainerType, ImageAnalysisResult, MeasurementCreate } from '../types';

const { Title, Text, Paragraph } = Typography;
const { TextArea } = Input;

const Measurement = () => {
  const [step, setStep] = useState(0);
  const [captureMode, setCaptureMode] = useState<'camera' | 'upload'>('upload');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [containerTypes, setContainerTypes] = useState<ContainerType[]>([]);
  const [analysisResult, setAnalysisResult] = useState<ImageAnalysisResult | null>(null);
  const [savedMeasurement, setSavedMeasurement] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [form] = Form.useForm();

  const { analyzeImage, createMeasurement, isLoading } = useMeasurementStore();

  useEffect(() => {
    loadContainerTypes();
    return () => {
      stopCamera();
    };
  }, []);

  const loadContainerTypes = async () => {
    try {
      const data = await utilsService.getContainerTypes();
      setContainerTypes(data.container_types);
    } catch (error) {
      console.error('Failed to load container types:', error);
    }
  };

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: 1280, height: 720 },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setCaptureMode('camera');
    } catch (error) {
      message.error('Failed to access camera. Please use file upload instead.');
      console.error('Camera error:', error);
    }
  };

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const captureImage = useCallback(() => {
    if (!videoRef.current) return;

    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth;
    canvas.height = videoRef.current.videoHeight;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.drawImage(videoRef.current, 0, 0);
      canvas.toBlob((blob) => {
        if (blob) {
          const file = new File([blob], 'capture.jpg', { type: 'image/jpeg' });
          setSelectedFile(file);
          setPreviewUrl(URL.createObjectURL(blob));
          stopCamera();
          setStep(1);
        }
      }, 'image/jpeg');
    }
  }, []);

  const handleFileSelect = (file: File) => {
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setCaptureMode('upload');
    setStep(1);
    return false;
  };

  const handleAnalyze = async () => {
    if (!selectedFile) {
      message.error('Please capture or upload an image first');
      return;
    }

    const values = form.getFieldsValue();
    try {
      const result = await analyzeImage(
        selectedFile,
        values.container_type || 'measuring_cup',
        values.marker_size_cm || 5.0
      );
      setAnalysisResult(result);
      form.setFieldsValue({
        volume_ml: result.estimated_volume_ml,
        color_code: result.color_code,
      });
      setStep(2);
    } catch (error) {
      message.error('Image analysis failed. Please try again.');
    }
  };

  const handleSave = async () => {
    try {
      const values = await form.validateFields();
      const measurementData: MeasurementCreate = {
        patient_id: values.patient_id,
        measurement_type: values.measurement_type,
        volume_ml: values.volume_ml,
        color_code: values.color_code,
        container_type: values.container_type,
        image_path: analysisResult?.image_path || undefined,
        confidence_score: analysisResult?.confidence_score,
        aruco_calibrated: analysisResult?.aruco_detected || false,
        notes: values.notes,
      };

      await createMeasurement(measurementData);
      message.success('Measurement saved successfully!');
      setSavedMeasurement(true);
      setStep(3);
    } catch (error) {
      if ((error as Error).message === 'Saved offline') {
        message.warning('Saved offline - will sync when connected');
        setSavedMeasurement(true);
        setStep(3);
      } else {
        message.error('Failed to save measurement');
      }
    }
  };

  const resetForm = () => {
    setStep(0);
    setSelectedFile(null);
    setPreviewUrl(null);
    setAnalysisResult(null);
    setSavedMeasurement(false);
    form.resetFields();
    stopCamera();
  };

  const getHydrationColor = (status: string) => {
    if (status.includes('Well') || status.includes('Optimal')) return 'green';
    if (status.includes('Mild')) return 'gold';
    if (status.includes('Dehydrated')) return 'orange';
    return 'red';
  };

  return (
    <div>
      <Title level={3}>New Measurement</Title>

      <Steps
        current={step}
        style={{ marginBottom: 24 }}
        items={[
          { title: 'Capture' },
          { title: 'Configure' },
          { title: 'Analyze' },
          { title: 'Complete' },
        ]}
      />

      {step === 0 && (
        <Row gutter={[16, 16]}>
          <Col xs={24} md={12}>
            <Card
              title="Camera Capture"
              extra={
                captureMode === 'camera' ? (
                  <Button danger onClick={stopCamera}>Stop</Button>
                ) : (
                  <Button type="primary" icon={<CameraOutlined />} onClick={startCamera}>
                    Start Camera
                  </Button>
                )
              }
            >
              {captureMode === 'camera' ? (
                <div className="camera-container">
                  <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    className="camera-video"
                    style={{ width: '100%', borderRadius: 8 }}
                  />
                  <div style={{ marginTop: 16, textAlign: 'center' }}>
                    <Button
                      type="primary"
                      size="large"
                      icon={<CameraOutlined />}
                      onClick={captureImage}
                    >
                      Capture Photo
                    </Button>
                  </div>
                </div>
              ) : (
                <div style={{ textAlign: 'center', padding: 40 }}>
                  <CameraOutlined style={{ fontSize: 48, color: '#bfbfbf' }} />
                  <Paragraph type="secondary" style={{ marginTop: 16 }}>
                    Click "Start Camera" to capture a photo of the urine sample.
                    Position the ArUco marker next to the container for calibration.
                  </Paragraph>
                </div>
              )}
            </Card>
          </Col>

          <Col xs={24} md={12}>
            <Card title="File Upload">
              <Upload.Dragger
                accept="image/*"
                showUploadList={false}
                beforeUpload={handleFileSelect}
              >
                <p className="ant-upload-drag-icon">
                  <UploadOutlined style={{ fontSize: 48, color: '#1890ff' }} />
                </p>
                <p className="ant-upload-text">Click or drag image to upload</p>
                <p className="ant-upload-hint">
                  Upload a photo of the urine sample with ArUco marker visible
                </p>
              </Upload.Dragger>
            </Card>
          </Col>
        </Row>
      )}

      {step >= 1 && step < 3 && (
        <Row gutter={[16, 16]}>
          <Col xs={24} md={12}>
            <Card title="Captured Image">
              {previewUrl && (
                <img
                  src={previewUrl}
                  alt="Captured"
                  style={{ width: '100%', borderRadius: 8 }}
                />
              )}
              <div style={{ marginTop: 16, textAlign: 'center' }}>
                <Button icon={<ReloadOutlined />} onClick={resetForm}>
                  Retake / Re-upload
                </Button>
              </div>
            </Card>

            {analysisResult && (
              <Card title="Analysis Results" style={{ marginTop: 16 }}>
                <Space direction="vertical" style={{ width: '100%' }}>
                  <div>
                    <Text type="secondary">Color Detected:</Text>
                    <Tag
                      color={getHydrationColor(analysisResult.hydration_status)}
                      style={{ marginLeft: 8 }}
                    >
                      {analysisResult.color_description}
                    </Tag>
                  </div>
                  <div>
                    <Text type="secondary">Hydration Status:</Text>
                    <Tag
                      color={getHydrationColor(analysisResult.hydration_status)}
                      style={{ marginLeft: 8 }}
                    >
                      {analysisResult.hydration_status}
                    </Tag>
                  </div>
                  <div>
                    <Text type="secondary">Confidence:</Text>
                    <Text strong style={{ marginLeft: 8 }}>
                      {analysisResult.confidence_score}%
                    </Text>
                  </div>
                  <div>
                    <Text type="secondary">ArUco Marker:</Text>
                    <Tag
                      color={analysisResult.aruco_detected ? 'green' : 'orange'}
                      style={{ marginLeft: 8 }}
                    >
                      {analysisResult.aruco_detected ? 'Detected' : 'Not Detected'}
                    </Tag>
                  </div>
                  {analysisResult.estimated_volume_ml && (
                    <div>
                      <Text type="secondary">Estimated Volume:</Text>
                      <Text strong style={{ marginLeft: 8 }}>
                        {analysisResult.estimated_volume_ml} ml
                      </Text>
                    </div>
                  )}

                  <Divider />
                  <Text strong>Recommendations:</Text>
                  {analysisResult.recommendations.map((rec, idx) => (
                    <Alert
                      key={idx}
                      message={rec}
                      type={
                        rec.includes('URGENT') ? 'error' :
                        rec.includes('Recommend') ? 'warning' : 'info'
                      }
                      showIcon
                      style={{ marginTop: 8 }}
                    />
                  ))}
                </Space>
              </Card>
            )}
          </Col>

          <Col xs={24} md={12}>
            <Card title="Measurement Details">
              <Form
                form={form}
                layout="vertical"
                initialValues={{
                  measurement_type: 'urine_output',
                  container_type: 'measuring_cup',
                  marker_size_cm: 5.0,
                }}
              >
                <Form.Item
                  name="patient_id"
                  label="Patient ID"
                  rules={[{ required: true, message: 'Patient ID is required' }]}
                >
                  <Input placeholder="Enter patient ID" />
                </Form.Item>

                <Form.Item
                  name="measurement_type"
                  label="Measurement Type"
                  rules={[{ required: true }]}
                >
                  <Select>
                    <Select.Option value="urine_output">Urine Output</Select.Option>
                    <Select.Option value="fluid_input">Fluid Input</Select.Option>
                  </Select>
                </Form.Item>

                <Form.Item name="container_type" label="Container Type">
                  <Select>
                    {containerTypes.map((ct) => (
                      <Select.Option key={ct.id} value={ct.id}>
                        {ct.name} (~{ct.typical_volume_ml}ml)
                      </Select.Option>
                    ))}
                  </Select>
                </Form.Item>

                <Form.Item name="marker_size_cm" label="ArUco Marker Size (cm)">
                  <InputNumber min={2} max={10} step={0.5} style={{ width: '100%' }} />
                </Form.Item>

                {step === 1 && (
                  <Button
                    type="primary"
                    block
                    onClick={handleAnalyze}
                    loading={isLoading}
                  >
                    Analyze Image
                  </Button>
                )}

                {step === 2 && (
                  <>
                    <Divider />
                    <Form.Item
                      name="volume_ml"
                      label="Volume (ml)"
                      rules={[{ required: true, message: 'Volume is required' }]}
                    >
                      <InputNumber min={0} max={10000} style={{ width: '100%' }} />
                    </Form.Item>

                    <Form.Item name="color_code" label="Urine Color">
                      <Select>
                        <Select.Option value="pale_straw">Pale Straw</Select.Option>
                        <Select.Option value="transparent_yellow">Transparent Yellow</Select.Option>
                        <Select.Option value="dark_yellow">Dark Yellow</Select.Option>
                        <Select.Option value="amber">Amber</Select.Option>
                        <Select.Option value="orange">Orange</Select.Option>
                        <Select.Option value="brown">Brown</Select.Option>
                      </Select>
                    </Form.Item>

                    <Form.Item name="notes" label="Notes">
                      <TextArea rows={3} placeholder="Additional observations..." />
                    </Form.Item>

                    <Button
                      type="primary"
                      block
                      icon={<SaveOutlined />}
                      onClick={handleSave}
                      loading={isLoading}
                    >
                      Save Measurement
                    </Button>
                  </>
                )}
              </Form>
            </Card>
          </Col>
        </Row>
      )}

      {step === 3 && (
        <Result
          status="success"
          icon={<CheckCircleOutlined />}
          title="Measurement Saved Successfully!"
          subTitle={
            savedMeasurement
              ? 'Your measurement has been recorded and any clinical alerts have been generated.'
              : 'Saved offline - will sync when connected.'
          }
          extra={[
            <Button type="primary" key="new" onClick={resetForm}>
              New Measurement
            </Button>,
            <Button key="history" href="/history">
              View History
            </Button>,
          ]}
        />
      )}
    </div>
  );
};

export default Measurement;
