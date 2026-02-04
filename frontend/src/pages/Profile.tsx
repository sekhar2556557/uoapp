import { useState } from 'react';
import {
  Card,
  Form,
  Input,
  Button,
  Typography,
  Divider,
  message,
  Avatar,
  Row,
  Col,
  Tag,
} from 'antd';
import { UserOutlined, SaveOutlined, LockOutlined } from '@ant-design/icons';
import { useAuthStore } from '../store';
import { userService } from '../services';

const { Title, Text } = Typography;

const Profile = () => {
  const { user, fetchUser } = useAuthStore();
  const [loading, setLoading] = useState(false);
  const [passwordLoading, setPasswordLoading] = useState(false);
  const [profileForm] = Form.useForm();
  const [passwordForm] = Form.useForm();

  const handleUpdateProfile = async (values: {
    full_name?: string;
    organization?: string;
  }) => {
    setLoading(true);
    try {
      await userService.updateMe(values);
      await fetchUser();
      message.success('Profile updated successfully');
    } catch (error) {
      message.error('Failed to update profile');
    }
    setLoading(false);
  };

  const handleChangePassword = async (values: {
    current_password: string;
    new_password: string;
    confirm_password: string;
  }) => {
    if (values.new_password !== values.confirm_password) {
      message.error('New passwords do not match');
      return;
    }

    setPasswordLoading(true);
    try {
      await userService.changePassword(values.current_password, values.new_password);
      passwordForm.resetFields();
      message.success('Password changed successfully');
    } catch (error) {
      message.error('Failed to change password. Check your current password.');
    }
    setPasswordLoading(false);
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'admin':
        return 'purple';
      case 'doctor':
        return 'blue';
      case 'nurse':
        return 'green';
      default:
        return 'default';
    }
  };

  return (
    <div>
      <Title level={3}>Profile</Title>

      <Row gutter={24}>
        <Col xs={24} lg={8}>
          <Card>
            <div style={{ textAlign: 'center' }}>
              <Avatar size={100} icon={<UserOutlined />} />
              <Title level={4} style={{ marginTop: 16, marginBottom: 4 }}>
                {user?.full_name || 'User'}
              </Title>
              <Text type="secondary">{user?.email}</Text>
              <div style={{ marginTop: 12 }}>
                <Tag color={getRoleColor(user?.role || '')}>
                  {user?.role?.toUpperCase()}
                </Tag>
              </div>
              {user?.organization && (
                <Text type="secondary" style={{ display: 'block', marginTop: 8 }}>
                  {user.organization}
                </Text>
              )}
            </div>

            <Divider />

            <div>
              <Text type="secondary">Member since</Text>
              <div>
                {user?.created_at
                  ? new Date(user.created_at).toLocaleDateString()
                  : 'N/A'}
              </div>
            </div>
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          <Card title="Edit Profile">
            <Form
              form={profileForm}
              layout="vertical"
              onFinish={handleUpdateProfile}
              initialValues={{
                full_name: user?.full_name,
                organization: user?.organization,
              }}
            >
              <Form.Item name="full_name" label="Full Name">
                <Input placeholder="Enter your full name" />
              </Form.Item>

              <Form.Item name="organization" label="Organization">
                <Input placeholder="Enter your organization" />
              </Form.Item>

              <Form.Item>
                <Button
                  type="primary"
                  htmlType="submit"
                  icon={<SaveOutlined />}
                  loading={loading}
                >
                  Save Changes
                </Button>
              </Form.Item>
            </Form>
          </Card>

          <Card title="Change Password" style={{ marginTop: 16 }}>
            <Form
              form={passwordForm}
              layout="vertical"
              onFinish={handleChangePassword}
            >
              <Form.Item
                name="current_password"
                label="Current Password"
                rules={[{ required: true, message: 'Please enter current password' }]}
              >
                <Input.Password
                  prefix={<LockOutlined />}
                  placeholder="Current password"
                />
              </Form.Item>

              <Form.Item
                name="new_password"
                label="New Password"
                rules={[
                  { required: true, message: 'Please enter new password' },
                  { min: 8, message: 'Password must be at least 8 characters' },
                ]}
              >
                <Input.Password
                  prefix={<LockOutlined />}
                  placeholder="New password"
                />
              </Form.Item>

              <Form.Item
                name="confirm_password"
                label="Confirm New Password"
                rules={[
                  { required: true, message: 'Please confirm new password' },
                ]}
              >
                <Input.Password
                  prefix={<LockOutlined />}
                  placeholder="Confirm new password"
                />
              </Form.Item>

              <Form.Item>
                <Button
                  type="primary"
                  htmlType="submit"
                  icon={<LockOutlined />}
                  loading={passwordLoading}
                >
                  Change Password
                </Button>
              </Form.Item>
            </Form>
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default Profile;
