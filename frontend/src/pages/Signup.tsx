import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Form, Input, Button, Select, message, Typography } from 'antd';
import { MailOutlined, LockOutlined, UserOutlined, BankOutlined } from '@ant-design/icons';
import { useAuthStore } from '../store';

const { Title, Text } = Typography;

const Signup = () => {
  const [loading, setLoading] = useState(false);
  const { signup } = useAuthStore();

  const onFinish = async (values: {
    email: string;
    password: string;
    confirm_password: string;
    full_name?: string;
    organization?: string;
    role?: string;
  }) => {
    if (values.password !== values.confirm_password) {
      message.error('Passwords do not match');
      return;
    }

    setLoading(true);
    try {
      await signup(values.email, values.password, values.full_name, values.organization);
      message.success('Account created successfully!');
    } catch (error: unknown) {
      const errorMessage = error instanceof Error ? error.message : 'Signup failed';
      message.error(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-container">
      <div className="auth-card">
        <div className="auth-logo">
          <Title level={2} style={{ color: '#1890ff', marginBottom: 8 }}>
            MaternaKARE
          </Title>
          <Text type="secondary">Create your account</Text>
        </div>

        <Form
          name="signup"
          onFinish={onFinish}
          autoComplete="off"
          layout="vertical"
          size="large"
          initialValues={{ role: 'nurse' }}
        >
          <Form.Item
            name="email"
            rules={[
              { required: true, message: 'Please enter your email' },
              { type: 'email', message: 'Please enter a valid email' },
            ]}
          >
            <Input
              prefix={<MailOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="Email"
            />
          </Form.Item>

          <Form.Item
            name="full_name"
            rules={[{ required: true, message: 'Please enter your full name' }]}
          >
            <Input
              prefix={<UserOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="Full Name"
            />
          </Form.Item>

          <Form.Item name="organization">
            <Input
              prefix={<BankOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="Organization (Optional)"
            />
          </Form.Item>

          <Form.Item name="role" label="Role">
            <Select>
              <Select.Option value="nurse">Nurse</Select.Option>
              <Select.Option value="doctor">Doctor</Select.Option>
            </Select>
          </Form.Item>

          <Form.Item
            name="password"
            rules={[
              { required: true, message: 'Please enter a password' },
              { min: 8, message: 'Password must be at least 8 characters' },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="Password"
            />
          </Form.Item>

          <Form.Item
            name="confirm_password"
            rules={[
              { required: true, message: 'Please confirm your password' },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined style={{ color: '#bfbfbf' }} />}
              placeholder="Confirm Password"
            />
          </Form.Item>

          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block>
              Create Account
            </Button>
          </Form.Item>
        </Form>

        <div style={{ textAlign: 'center' }}>
          <Text type="secondary">
            Already have an account? <Link to="/login">Sign in</Link>
          </Text>
        </div>
      </div>
    </div>
  );
};

export default Signup;
