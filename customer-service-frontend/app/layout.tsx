import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: '知学助手｜教育智能客服工作台',
  description: '面向在线教育场景的智能客服调试与演示控制台',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
