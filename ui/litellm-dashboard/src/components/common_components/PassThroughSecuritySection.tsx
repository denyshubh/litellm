import React from "react";
import { Card, Title, Subtitle, Text } from "@tremor/react";
import { Form, Switch } from "antd";

export interface PassThroughSecuritySectionProps {
  premiumUser: boolean;
  authEnabled: boolean;
  onAuthChange: (checked: boolean) => void;
}

/**
 * Reusable Security section for pass-through endpoints
 * Shows authentication toggle for premium users or upgrade message for free users
 */
const PassThroughSecuritySection: React.FC<PassThroughSecuritySectionProps> = ({
  premiumUser,
  authEnabled,
  onAuthChange,
}) => {
  return (
    <Card className="p-6">
      <Title className="text-lg font-semibold text-gray-900 mb-2">Security</Title>
      <Subtitle className="text-gray-600 mb-4">
        When enabled, requests to this endpoint will require a valid LiteLLM Virtual Key
      </Subtitle>
      <Form.Item name="auth" valuePropName="checked" className="mb-0">
        <Switch
          checked={authEnabled}
          onChange={(checked) => {
            onAuthChange(checked);
          }}
        />
      </Form.Item>
    </Card>
  );
};

export default PassThroughSecuritySection;
