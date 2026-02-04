import { useState } from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import {
  Layout,
  Menu,
  Avatar,
  Dropdown,
  Badge,
  Typography,
  Space,
  Button,
} from 'antd';
import {
  DashboardOutlined,
  ExperimentOutlined,
  HistoryOutlined,
  AlertOutlined,
  FileTextOutlined,
  SettingOutlined,
  UserOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  AimOutlined,
  SyncOutlined,
  BarChartOutlined,
  BuildOutlined,
} from '@ant-design/icons';
import { useAuthStore, useAlertStore, useMeasurementStore } from '../../store';
import { useOnlineStatus } from '../../hooks';

const { Header, Sider, Content } = Layout;
const { Text } = Typography;

const MainLayout = () => {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuthStore();
  const { stats } = useAlertStore();
  const { pendingCount, syncOffline } = useMeasurementStore();
  const isOnline = useOnlineStatus();

  const menuItems = [
    {
      key: '/',
      icon: <DashboardOutlined />,
      label: 'Dashboard',
    },
    {
      key: '/measurement',
      icon: <ExperimentOutlined />,
      label: 'New Measurement',
    },
    {
      key: '/history',
      icon: <HistoryOutlined />,
      label: 'History',
    },
    {
      key: '/alerts',
      icon: (
        <Badge count={stats?.unacknowledged || 0} size="small" offset={[8, 0]}>
          <AlertOutlined />
        </Badge>
      ),
      label: 'Alerts',
    },
    {
      key: '/reports',
      icon: <FileTextOutlined />,
      label: 'Reports',
    },
    {
      key: '/analytics',
      icon: <BarChartOutlined />,
      label: 'Analytics',
    },
    {
      key: '/report-builder',
      icon: <BuildOutlined />,
      label: 'Report Builder',
    },
    {
      key: '/calibration',
      icon: <AimOutlined />,
      label: 'Calibration',
    },
    {
      key: '/settings',
      icon: <SettingOutlined />,
      label: 'Settings',
    },
  ];

  const userMenuItems = [
    {
      key: 'profile',
      icon: <UserOutlined />,
      label: 'Profile',
      onClick: () => navigate('/profile'),
    },
    {
      key: 'settings',
      icon: <SettingOutlined />,
      label: 'Settings',
      onClick: () => navigate('/settings'),
    },
    {
      type: 'divider' as const,
    },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: 'Logout',
      onClick: async () => {
        await logout();
        navigate('/login');
      },
    },
  ];

  const handleSync = async () => {
    if (isOnline && pendingCount > 0) {
      await syncOffline();
    }
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        trigger={null}
        collapsible
        collapsed={collapsed}
        theme="light"
        style={{
          boxShadow: '2px 0 8px rgba(0,0,0,0.05)',
          position: 'fixed',
          left: 0,
          top: 0,
          bottom: 0,
          zIndex: 100,
        }}
      >
        <div
          style={{
            height: 64,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            borderBottom: '1px solid #f0f0f0',
          }}
        >
          {collapsed ? (
            <Text strong style={{ fontSize: 18, color: '#1890ff' }}>MK</Text>
          ) : (
            <Text strong style={{ fontSize: 18, color: '#1890ff' }}>MaternaKARE</Text>
          )}
        </div>
        <Menu
          mode="inline"
          selectedKeys={[location.pathname]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
          style={{ borderRight: 0 }}
        />
      </Sider>

      <Layout style={{ marginLeft: collapsed ? 80 : 200, transition: 'margin-left 0.2s' }}>
        <Header
          style={{
            padding: '0 24px',
            background: '#fff',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            boxShadow: '0 1px 4px rgba(0,0,0,0.05)',
            position: 'sticky',
            top: 0,
            zIndex: 99,
          }}
        >
          <Button
            type="text"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setCollapsed(!collapsed)}
            style={{ fontSize: 16 }}
          />

          <Space size="middle">
            {pendingCount > 0 && (
              <Badge count={pendingCount}>
                <Button
                  type="text"
                  icon={<SyncOutlined spin={!isOnline} />}
                  onClick={handleSync}
                  disabled={!isOnline}
                >
                  {isOnline ? 'Sync' : 'Offline'}
                </Button>
              </Badge>
            )}

            <Badge dot={!!stats && stats.red_count > 0}>
              <Button
                type="text"
                icon={<AlertOutlined />}
                onClick={() => navigate('/alerts')}
              />
            </Badge>

            <Dropdown menu={{ items: userMenuItems }} placement="bottomRight">
              <Space style={{ cursor: 'pointer' }}>
                <Avatar icon={<UserOutlined />} />
                <Text>{user?.full_name || user?.email}</Text>
              </Space>
            </Dropdown>
          </Space>
        </Header>

        <Content
          style={{
            margin: 24,
            minHeight: 280,
          }}
        >
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
};

export default MainLayout;
