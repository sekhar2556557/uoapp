import { useEffect, useState } from 'react';
import {
  Card,
  Form,
  Select,
  Switch,
  Button,
  Typography,
  Divider,
  Space,
  message,
  Row,
  Col,
} from 'antd';
import { SaveOutlined, ReloadOutlined } from '@ant-design/icons';
import { settingsService } from '../services';
import type { UserSettings } from '../types';

const { Title, Text } = Typography;

const Settings = () => {
  const [loading, setLoading] = useState(false);
  const [, setSettings] = useState<UserSettings | null>(null);
  const [form] = Form.useForm();

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    setLoading(true);
    try {
      const data = await settingsService.get();
      setSettings(data);
      form.setFieldsValue({
        default_container_type: data.default_container_type,
        ...data.alert_preferences,
        ...data.display_preferences,
      });
    } catch (error) {
      message.error('Failed to load settings');
    }
    setLoading(false);
  };

  const handleSave = async () => {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      await settingsService.update({
        default_container_type: values.default_container_type,
        alert_preferences: {
          email_notifications: values.email_notifications,
          push_notifications: values.push_notifications,
          alert_sound: values.alert_sound,
          amber_alerts: values.amber_alerts,
          red_alerts: values.red_alerts,
        },
        display_preferences: {
          theme: values.theme,
          language: values.language,
          units: values.units,
          date_format: values.date_format,
          dashboard_layout: values.dashboard_layout,
        },
      });
      message.success('Settings saved successfully');
    } catch (error) {
      message.error('Failed to save settings');
    }
    setLoading(false);
  };

  return (
    <div>
      <Title level={3}>Settings</Title>

      <Form form={form} layout="vertical">
        <Row gutter={24}>
          <Col xs={24} lg={12}>
            <Card title="Measurement Preferences" loading={loading}>
              <Form.Item name="default_container_type" label="Default Container Type">
                <Select>
                  <Select.Option value="measuring_cup">Measuring Cup</Select.Option>
                  <Select.Option value="urinal">Urinal</Select.Option>
                  <Select.Option value="bedpan">Bedpan</Select.Option>
                  <Select.Option value="catheter_bag">Catheter Bag</Select.Option>
                  <Select.Option value="graduated_cylinder">Graduated Cylinder</Select.Option>
                  <Select.Option value="specimen_cup">Specimen Cup</Select.Option>
                </Select>
              </Form.Item>
            </Card>

            <Card title="Alert Preferences" style={{ marginTop: 16 }} loading={loading}>
              <Form.Item
                name="email_notifications"
                label="Email Notifications"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>

              <Form.Item
                name="push_notifications"
                label="Push Notifications"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>

              <Form.Item name="alert_sound" label="Alert Sound" valuePropName="checked">
                <Switch />
              </Form.Item>

              <Divider />

              <Text strong>Alert Types to Receive:</Text>

              <Form.Item
                name="red_alerts"
                label="Red (Urgent) Alerts"
                valuePropName="checked"
                style={{ marginTop: 16 }}
              >
                <Switch />
              </Form.Item>

              <Form.Item name="amber_alerts" label="Amber (Warning) Alerts" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Card>
          </Col>

          <Col xs={24} lg={12}>
            <Card title="Display Preferences" loading={loading}>
              <Form.Item name="theme" label="Theme">
                <Select>
                  <Select.Option value="light">Light</Select.Option>
                  <Select.Option value="dark">Dark</Select.Option>
                  <Select.Option value="system">System</Select.Option>
                </Select>
              </Form.Item>

              <Form.Item name="language" label="Language">
                <Select>
                  <Select.Option value="en">English</Select.Option>
                  <Select.Option value="es">Spanish</Select.Option>
                  <Select.Option value="fr">French</Select.Option>
                  <Select.Option value="de">German</Select.Option>
                </Select>
              </Form.Item>

              <Form.Item name="units" label="Units">
                <Select>
                  <Select.Option value="metric">Metric (ml, kg)</Select.Option>
                  <Select.Option value="imperial">Imperial (oz, lb)</Select.Option>
                </Select>
              </Form.Item>

              <Form.Item name="date_format" label="Date Format">
                <Select>
                  <Select.Option value="DD/MM/YYYY">DD/MM/YYYY</Select.Option>
                  <Select.Option value="MM/DD/YYYY">MM/DD/YYYY</Select.Option>
                  <Select.Option value="YYYY-MM-DD">YYYY-MM-DD</Select.Option>
                </Select>
              </Form.Item>

              <Form.Item name="dashboard_layout" label="Dashboard Layout">
                <Select>
                  <Select.Option value="default">Default</Select.Option>
                  <Select.Option value="compact">Compact</Select.Option>
                  <Select.Option value="detailed">Detailed</Select.Option>
                </Select>
              </Form.Item>
            </Card>
          </Col>
        </Row>

        <Divider />

        <Space>
          <Button
            type="primary"
            icon={<SaveOutlined />}
            onClick={handleSave}
            loading={loading}
          >
            Save Settings
          </Button>
          <Button icon={<ReloadOutlined />} onClick={loadSettings} loading={loading}>
            Reset
          </Button>
        </Space>
      </Form>
    </div>
  );
};

export default Settings;
