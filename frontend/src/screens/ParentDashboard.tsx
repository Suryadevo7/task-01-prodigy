import React, { useEffect, useState } from 'react';
import { View, Text, Button, Alert, StyleSheet } from 'react-native';
import * as Location from 'expo-location';
import client from '../api/client';
import { useWS } from '../state/websocket';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../App';

export default function ParentDashboard({ navigation }: NativeStackScreenProps<RootStackParamList, 'ParentDashboard'>) {
  const { addListener } = useWS();
  const [bookingId, setBookingId] = useState<string | null>(null);

  useEffect(() => {
    return addListener((msg) => {
      if (msg?.type === 'booking_update') {
        const status = msg.payload?.status;
        const id = msg.payload?.booking_id;
        if (id) setBookingId(id);
        if (status === 'confirmed') {
          Alert.alert('Confirmed', 'A babysitter accepted your request.');
          navigation.navigate('BookingConfirmation', { bookingId: id });
        } else if (status === 'retrying') {
          // Optional toast
        } else if (status === 'timeout') {
          Alert.alert('Timeout', 'No babysitter available. Try again later.');
        }
      }
    });
  }, [addListener]);

  const requestBooking = async () => {
    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== 'granted') {
      Alert.alert('Permission denied', 'Location permission is required to book nearby babysitters.');
      return;
    }
    const loc = await Location.getCurrentPositionAsync({});
    try {
      const res = await client.post('/bookings/start', {
        lat: loc.coords.latitude,
        lng: loc.coords.longitude,
        timeout_seconds: 15,
      });
      setBookingId(res.data.booking_id);
      Alert.alert('Searching', 'Looking for babysitters nearby...');
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to start booking');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Parent Dashboard</Text>
      <Button title="Book Any Babysitter Near Me" onPress={requestBooking} />
      {bookingId && <Text style={{ marginTop: 8 }}>Booking ID: {bookingId}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  title: { fontSize: 24, fontWeight: 'bold', marginBottom: 16 },
});