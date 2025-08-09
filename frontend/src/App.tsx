import React from 'react';
import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { AuthProvider, useAuth } from './state/auth';
import { WebSocketProvider } from './state/websocket';
import ParentSignup from './screens/ParentSignup';
import BabysitterSignup from './screens/BabysitterSignup';
import Login from './screens/Login';
import Profile from './screens/Profile';
import ParentDashboard from './screens/ParentDashboard';
import BabysitterDashboard from './screens/BabysitterDashboard';
import BookingConfirmation from './screens/BookingConfirmation';
import History from './screens/History';

export type RootStackParamList = {
  Login: undefined;
  ParentSignup: undefined;
  BabysitterSignup: undefined;
  Profile: undefined;
  ParentDashboard: undefined;
  BabysitterDashboard: undefined;
  BookingConfirmation: { bookingId: string } | undefined;
  History: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

function Routes() {
  const { token, role } = useAuth();

  if (!token) {
    return (
      <Stack.Navigator>
        <Stack.Screen name="Login" component={Login} options={{ headerShown: false }} />
        <Stack.Screen name="ParentSignup" component={ParentSignup} options={{ title: 'Parent Sign Up' }} />
        <Stack.Screen name="BabysitterSignup" component={BabysitterSignup} options={{ title: 'Babysitter Sign Up' }} />
      </Stack.Navigator>
    );
  }

  return (
    <Stack.Navigator>
      <Stack.Screen name="Profile" component={Profile} options={{ title: 'Edit Profile' }} />
      {role === 'parent' ? (
        <>
          <Stack.Screen name="ParentDashboard" component={ParentDashboard} options={{ title: 'Parent Dashboard' }} />
          <Stack.Screen name="BookingConfirmation" component={BookingConfirmation} options={{ title: 'Booking' }} />
        </>
      ) : (
        <Stack.Screen name="BabysitterDashboard" component={BabysitterDashboard} options={{ title: 'Babysitter Dashboard' }} />
      )}
      <Stack.Screen name="History" component={History} options={{ title: 'History' }} />
    </Stack.Navigator>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <WebSocketProvider>
        <NavigationContainer>
          <Routes />
        </NavigationContainer>
      </WebSocketProvider>
    </AuthProvider>
  );
}